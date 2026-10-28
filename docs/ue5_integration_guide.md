# UE5 Integration Guide (ElderRIng 5.8 project)

**Audience:** whoever builds the UE5 side (the backend is done and tested).
**Server:** `startserver.bat` (brain server v2, `server/app.py`)
**Protocol:** `docs/protocol_v1.md`
**Mock of a correct UE5 client:** `python -m tools.mock_ue_client --mode v1`
**Status of the UE project:** not modified by the backend work. The C++ below are sketches to adapt; check the signatures against your engine headers.

---

## 1. Two ways to connect

| Path | Effort | What the brain can learn |
|---|---|---|
| **A. Keep the current `NeuralAIComponent`** (legacy shim on `ws://127.0.0.1:8000/ws`) | None, works today | Very little. The component sends no key events, hits or damage dealt, and reports bot health as 100. The brain sees only damage taken and shot starts. Orders now arrive at the correct scale (meters converted to cm, ground plane X/Y) |
| **B. Upgrade to protocol v1** (`ws://127.0.0.1:8000/v1/ws`) | About 1–2 days | Everything the Pygame build provides: behavior features, player archetype, HP-race rewards, LLM orders, order results |

Use A to check the connection, then do B for the capstone results.

---

## 2. Upgrade checklist (protocol v1)

| # | Step | Where | Section |
|---|---|---|---|
| 1 | Connect to `/v1/ws`, send `hello` with role `ue5`, the API key, and `world {100, "z"}` | `NeuralAIComponent` | 3.1 |
| 2 | Stable bot IDs (no index fallback), real max health | `ScanForBots` | 3.2 |
| 3 | `match_start` with roster, player max HP, world bounds, cover points | match begin | 3.3 |
| 4 | `state` at 10 Hz (player + bots + pickups, `near_cover`) | Tick | 3.4 |
| 5 | `events`: key categories, shots, hits/damage dealt, damage taken, kills, death | input + damage handlers | 3.5 |
| 6 | Apply `plan` (blackboard Strategy/Role, aim noise, fire multiplier) | message handler | 3.6 |
| 7 | Execute `orders` through the blackboard, report `order_result` | message handler + BT | 3.7, 4 |
| 8 | On disconnect: restart BTs, reconnect with backoff, resume the session | socket callbacks | 3.8 |
| 9 | `match_end` with the outcome | match end | 3.9 |
| 10 | Test against the server and compare with the mock | | 6 |

Keys: the API key is in `data/ue5_api_key` on the server PC. Do not commit it; read it from a config file or a UPROPERTY set in the editor.

---

## 3. Steps in detail

### 3.1 Connect and hello

```cpp
// NeuralAIComponent.h
UPROPERTY(EditAnywhere, Category="Neural AI") FString ServerUrl = TEXT("ws://127.0.0.1:8000/v1/ws");
UPROPERTY(EditAnywhere, Category="Neural AI") FString ApiKey;          // paste data/ue5_api_key
FString SessionId;                                                      // from welcome, for resume

// NeuralAIComponent.cpp
void UNeuralAIComponent::Connect()
{
    WebSocket = FWebSocketsModule::Get().CreateWebSocket(ServerUrl);
    WebSocket->OnConnected().AddWeakLambda(this, [this]() { bIsConnected = true; SendHello(); });
    WebSocket->OnMessage().AddWeakLambda(this, [this](const FString& Msg) { OnMessageReceived(Msg); });
    WebSocket->OnClosed().AddWeakLambda(this, [this](int32, const FString&, bool) { HandleDisconnect(); });
    WebSocket->OnConnectionError().AddWeakLambda(this, [this](const FString&) { HandleDisconnect(); });
    WebSocket->Connect();
}

void UNeuralAIComponent::SendHello()
{
    TSharedPtr<FJsonObject> World = MakeShared<FJsonObject>();
    World->SetNumberField(TEXT("units_per_meter"), 100.0);
    World->SetStringField(TEXT("up_axis"), TEXT("z"));
    TSharedPtr<FJsonObject> Msg = MakeShared<FJsonObject>();
    Msg->SetStringField(TEXT("type"), TEXT("hello"));
    Msg->SetNumberField(TEXT("protocol"), 1);
    Msg->SetStringField(TEXT("role"), TEXT("ue5"));
    Msg->SetStringField(TEXT("api_key"), ApiKey);
    Msg->SetStringField(TEXT("client_version"), TEXT("elderring-ue5.8"));
    Msg->SetObjectField(TEXT("world"), World);
    if (!SessionId.IsEmpty()) Msg->SetStringField(TEXT("resume_session"), SessionId);
    SendJson(Msg);
}

void UNeuralAIComponent::SendJson(const TSharedPtr<FJsonObject>& Obj)
{
    if (!WebSocket.IsValid() || !bIsConnected) return;
    FString Out;
    TSharedRef<TJsonWriter<>> W = TJsonWriterFactory<>::Create(&Out);
    FJsonSerializer::Serialize(Obj.ToSharedRef(), W);
    WebSocket->Send(Out);
}
```

`AddWeakLambda(this, ...)` replaces the raw `[this]` captures in the current code. A late socket callback after the component is destroyed is then ignored instead of touching freed memory. In `EndPlay`, also call `WebSocket->Close()` whatever `bIsConnected` says, and remove the bindings (`OnMessage().RemoveAll(this)` and so on).

Wait for `{"type": "welcome", "session_id": ...}` and store `SessionId`. An `{"type": "error", "code": "auth"}` reply means the API key is wrong.

### 3.2 Stable bot IDs and real health

The current `ScanForBots` gives IDs from a counter, and `ExecuteBotOrder` falls back to the bot's position in the `TMap` when an ID is unknown. After a bot dies, that fallback sends orders to the wrong bot.

- Use a stable ID per pawn for the whole match, for example the pawn's name (`Pawn->GetName()`) or a counter assigned once and stored on the pawn.
- Store pawns as `TMap<FString, TWeakObjectPtr<APawn>>`.
- Remove the index fallback. An unknown ID means the bot is gone; ignore the order.
- Report real health. The bots use `AC_HealthComponent` ("Character Health"). The simplest route is a BlueprintCallable setter the bot Blueprint calls from its damage event:

```cpp
UFUNCTION(BlueprintCallable, Category="Neural AI")
void ReportBotHealth(APawn* Bot, float Health, float MaxHealth);   // caches into the tracked-bot record
```

If you prefer to read the Blueprint variable from C++, Blueprint floats are doubles in UE5:

```cpp
static double ReadNumber(UObject* Obj, FName Name, double Default)
{
    if (!Obj) return Default;
    if (FDoubleProperty* P = FindFProperty<FDoubleProperty>(Obj->GetClass(), Name)) return P->GetPropertyValue_InContainer(Obj);
    if (FFloatProperty* P = FindFProperty<FFloatProperty>(Obj->GetClass(), Name)) return P->GetPropertyValue_InContainer(Obj);
    return Default;
}
```

### 3.3 match_start

Send it once the bots are spawned and scanned, before the first `state`.

| Field | UE5 source |
|---|---|
| `match_id` | Any string, for example a timestamp |
| `round_duration` | Your round length in seconds |
| `player_max_hp` | Player health component maximum |
| `roster[]` | `{bot_id, type, max_hp}` for every bot (max health from the health component, not 100) |
| `world_bounds` | Two corners of the playable box in cm, e.g. the `NavMeshBoundsVolume` (`GetComponentsBoundingBox()` Min and Max). **Send this**: without it, plan targets are only loosely clamped |
| `cover_points` | Optional but recommended: locations of actors tagged `Cover` (`UGameplayStatics::GetAllActorsWithTag`), or points next to walls. Without them, ambush and hold plans use computed points |
| `contested` | Optional: centers of zones worth holding |

Positions are `[X, Y, Z]` in cm, exactly as `GetActorLocation()` returns them.

### 3.4 state at 10 Hz

```cpp
// every 0.1 s
Player: pos = Pawn->GetActorLocation(), vel = Pawn->GetVelocity(),
        yaw = Controller->GetControlRotation().Yaw, pitch = Controller->GetControlRotation().Pitch,
        hp = current health, ammo = current ammo, near_cover = IsNearCover(Pawn)
Bots:   for each tracked bot: id, pos, hp (real), alive
Pickups (optional, only when they change): ptype + pos
```

Send yaw exactly as UE reports it (0 = +X, 90 = +Y); the server converts it.

`near_cover` means a wall or low cover within 1.5 m. Floor-safe check: eight horizontal traces at chest height.

```cpp
bool UNeuralAIComponent::IsNearCover(const APawn* P) const
{
    const FVector Origin = P->GetActorLocation() + FVector(0, 0, 60);
    FCollisionQueryParams Q(SCENE_QUERY_STAT(NearCover), false, P);
    for (int32 i = 0; i < 8; ++i)
    {
        const FVector Dir = FRotator(0, i * 45.f, 0).Vector();
        FHitResult Hit;
        if (GetWorld()->LineTraceSingleByChannel(Hit, Origin, Origin + Dir * 150.f, ECC_Visibility, Q)) return true;
    }
    return false;
}
```

### 3.5 events (batch every 0.25 s)

Collect items into an array and flush it as one `events` message with an increasing `seq`. `t` is seconds since match start.

| Event | Where to record it |
|---|---|
| `key` + `cat` | Each Enhanced Input action's **Started** trigger: Move forward/back/left/right → `MOVE_F` / `MOVE_B` / `MOVE_L` / `MOVE_R`; Jump → `JUMP`; Sprint/dash → `DASH`; Fire → `FIRE`; weapon switch → `WEAPON`; interact → `USE`; reload → `RELOAD`. Any other key (Blueprint **Any Key** event, key not in your mapping) → `OTHER` |
| `shot` | Each projectile the player fires |
| `hit` + `amount` + `target` | Player projectile hits bot `target` |
| `damage_dealt` + `amount` + `target` | Bot's damage handler when the instigator is the player (also melee) |
| `damage_taken` + `amount` + `source` | Player's damage handler; `source` = the instigating bot's ID |
| `kill` + `target` | Player kills a bot |
| `death` | Player dies |
| `pickup` + `ptype` | Player collects a pickup |

Only categories are sent, never the actual key or text typed. This matters for the consent and privacy rules.

A Blueprint-friendly entry point:

```cpp
UFUNCTION(BlueprintCallable, Category="Neural AI") void RecordInput(const FString& Category);
UFUNCTION(BlueprintCallable, Category="Neural AI") void RecordShot();
UFUNCTION(BlueprintCallable, Category="Neural AI") void RecordDamageDealt(APawn* Bot, float Amount, bool bKilled);
UFUNCTION(BlueprintCallable, Category="Neural AI") void RecordDamageTaken(APawn* InstigatorBot, float Amount, bool bDied);
UFUNCTION(BlueprintCallable, Category="Neural AI") void RecordPickup(const FString& Type);
```

### 3.6 Apply plan

On each `plan` message (every 20 s):

- **Blackboard:** for each bot, set `Strategy` = `plan_id` and `Role` = `roles[bot_id]`.
- **Aim:** add a random cone of `aim_noise` radians to bot aim, for example `UKismetMathLibrary::RandomUnitVectorInConeInRadians(AimDir, AimNoise)`. Lead the player's velocity by the `lead` fraction.
- **Fire rate:** divide the fire interval by `fire_mult`.
- **HUD (optional):** show `archetype.label` and `rationale`.

### 3.7 Execute orders and report results

Do **not** stop and restart the behavior tree for every order (the current pause/restart cycle). Keep `BT_Guard` running and drive it through the blackboard (section 4). For each order:

```cpp
// keys: TargetLocation (Vector), HoldPosition (Bool), EngageRangeCm (Float), Action (String), OrderId (Int)
BB->SetValueAsVector(TEXT("TargetLocation"), TargetPos);   // target_pos already in cm on the ground plane
BB->SetValueAsBool(TEXT("HoldPosition"), bHold);
BB->SetValueAsFloat(TEXT("EngageRangeCm"), EngageRangeM * 100.f);
BB->SetValueAsString(TEXT("Action"), Action);
BB->SetValueAsInt(TEXT("OrderId"), OrderId);
```

**Report move results.** If you issue `MoveTo` from C++, check the request result:

```cpp
FPathFollowingRequestResult R = AIC->MoveTo(MoveReq, &NavPath);
if (R.Code == EPathFollowingRequestResult::Failed)        SendOrderResult(OrderId, BotID, TEXT("FAILED"));
else if (R.Code == EPathFollowingRequestResult::AlreadyAtGoal) SendOrderResult(OrderId, BotID, TEXT("ALREADY_AT_GOAL"));
```

The current code ignores this result. A failed `MoveTo` then leaves the bot idle, and the next tick restarts the behavior tree.

**Report completion.** Bind once per bot when it is registered:

```cpp
// payload BotID is passed after the delegate's own parameters
PathComp->OnRequestFinished.AddUObject(this, &UNeuralAIComponent::OnBotMoveFinished, BotID);

void UNeuralAIComponent::OnBotMoveFinished(FAIRequestID RequestID, const FPathFollowingResult& Result, FString BotID)
{
    const int32 OrderId = /* order currently assigned to BotID */;
    if (Result.IsSuccess())                     SendOrderResult(OrderId, BotID, TEXT("SUCCESS"));
    else if (Result.HasFlag(FPathFollowingResultFlags::Blocked)) SendOrderResult(OrderId, BotID, TEXT("BLOCKED"));
    else if (Result.Code == EPathFollowingResult::Invalid)       SendOrderResult(OrderId, BotID, TEXT("FAILED"));
    // Aborted (a newer move replaced it) needs no report
}
```

If `MoveTo` runs inside the behavior tree instead, report from a small BT task or service after the MoveTo node: success → `SUCCESS`, failure → `FAILED`.

The server answers `FAILED` / `BLOCKED` with an alternative target for that bot. For a non-hold order it answers `ALREADY_AT_GOAL` with an order toward the player.

### 3.8 Disconnects

The current code has two disconnect problems:
- If the socket closes while bots are paused for a server order, `TickComponent` returns early and those bots stay frozen.
- There is no reconnect.

Fix both:

```cpp
void UNeuralAIComponent::HandleDisconnect()
{
    bIsConnected = false;
    for (auto& Pair : TrackedBots)                       // give bots back to their local BT logic
        if (APawn* P = Pair.Value.Get())
            if (AAIController* AIC = Cast<AAIController>(P->GetController()))
                if (UBlackboardComponent* BB = AIC->GetBlackboardComponent())
                    BB->ClearValue(TEXT("Action"));    // no server order: BT falls back to BT_Guard behaviour
    ReconnectDelay = FMath::Min(ReconnectDelay * 2.f, 30.f);   // 1, 2, 4 ... 30 s
    GetWorld()->GetTimerManager().SetTimer(ReconnectTimer, this, &UNeuralAIComponent::Connect, ReconnectDelay, false);
}
```

On reconnect within 30 s, `hello` carries `resume_session` and the match continues. Reset `ReconnectDelay` to 1 s after a `welcome`.

### 3.9 match_end

When the round ends, send `{"type": "match_end", "outcome": "win" | "loss" | "timeout", "t": <seconds>}`. The server replies `match_summary` and updates the shared policy. Leaving without `match_end` counts as `abort` after 30 s.

---

## 4. Behavior tree layout

| Blackboard key | Type | Set by |
|---|---|---|
| `Strategy` | String | plan |
| `Role` | String | plan |
| `Action` | String | order (cleared on disconnect) |
| `TargetLocation` | Vector | order |
| `HoldPosition` | Bool | order |
| `EngageRangeCm` | Float | order |
| `OrderId` | Int | order |
| `TargetActor` | Object | existing BT_Guard perception |

Suggested top of `BT_Guard`:

1. **Selector**
   - **Server order, hold** (decorator: `Action` is set and `HoldPosition` is true): MoveTo `TargetLocation` → stay there, shoot when `TargetActor` is set (service: face and fire).
   - **Server order, move** (decorator: `Action` is set and `HoldPosition` is false): MoveTo `TargetLocation`. An observer aborts the MoveTo when `TargetActor` is set and closer than `EngageRangeCm`; then run the existing combat subtree. `RETREAT` uses an engage range of 0, so it never aborts.
   - **Fallback:** the existing BT_Guard patrol and combat logic.

This removes the need for `StopLogic` / `RestartLogic` and `CheckAndRestartBehaviorTrees`. Bots react locally at full frame rate, and the server only steers.

---

## 5. Issues in the current C++ (from the code review)

| Issue | Effect | Fix |
|---|---|---|
| `MoveTo` result ignored (`ExecuteBotOrder`) | Failed or already-at-goal moves restart the BT on the next tick, so the order does nothing | Section 3.7 |
| BT not restarted when the socket closes | Paused bots freeze for the rest of the match | Section 3.8 |
| Index fallback for unknown bot IDs | Orders reach the wrong bot after a death | Section 3.2 |
| No reconnect | One network hiccup ends AI control | Section 3.8 |
| Raw `this` captured in socket lambdas | Possible use-after-free on late callbacks | `AddWeakLambda` (section 3.1) |
| Bot health hardcoded to 100, no bot ammo | Brain cannot tell how a fight is going; plan rewards are wrong | Section 3.2 |
| `Rotation` parameter of `SendPlayerTelemetry` unused | No yaw, so no strafing or heading features | Section 3.4 |
| Old server offsets of 15–25 units on the wrong axis | FLANK equalled ATTACK; RETREAT/HEAL finished instantly | Fixed on the server (meters, Z-up conversion) for both paths |

---

## 6. Testing

1. Start the server: `startserver.bat`.
2. Run the mock first to see correct traffic: `.\.venv\Scripts\python.exe -m tools.mock_ue_client --mode v1`. It prints the last order targets in cm and their distance from the player in meters (flank targets are about 18 m out, on the ground plane).
3. Play in the editor with the upgraded component. Watch:
   - the server console or `data/logs/server.jsonl`;
   - the dashboard at `http://127.0.0.1:8000/admin` (key in `data/admin.key`): active matches, windows, plan per archetype, LLM latency and fallback rate;
   - `python -m tools.admin_status` for the same data as JSON.
4. Checks:
   - `match_ack` arrives after `match_start`;
   - a `plan` arrives every 20 s;
   - `orders` targets are tens of meters (thousands of cm) from the player, with Z equal to the bot's own Z;
   - `match_summary.windows_used_for_update` equals `windows` (if not, the plausibility check rejected the data; check event timestamps and positions);
   - after a forced disconnect, bots keep fighting and the session resumes.

## 7. Troubleshooting

| Symptom | Likely cause |
|---|---|
| `error` `auth` right after connecting | Wrong `api_key`, or `role` not `ue5` |
| `error` `rate_limited` | Sending state every tick; send at 10 Hz and batch events |
| `error` `invalid` with a field name | Wrong type, e.g. a string where a number is expected, or `bot_id` longer than 40 characters |
| Orders go to the wrong bot | IDs not stable (section 3.2) |
| Archetype stays `null` | No `events` sent yet, or the window had too few samples |
| `windows_used_for_update` is 0 | Plausibility rejected the windows: impossible APM, identical key timing, or positions jumping more than 40 m/s between states |
| Bots stand still after an order | `MoveTo` failed and no `order_result` was sent, or `TargetLocation` is off the NavMesh |
