# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-bb5098ad6e414a603de7
"""Protocol for serialization and networking."""
import json
import struct
from enum import IntEnum
from typing import Dict, Any, Tuple

class MessageType(IntEnum):
    INPUT = 1
    STATE_SNAPSHOT = 2
    KILL_EVENT = 3
    SPAWN_EVENT = 4
    CHAT = 5
    RESOURCE_PICKUP = 6
    PHASE_CHANGE = 7
    PLAYER_JOIN = 8
    PLAYER_LEAVE = 9
    WELCOME = 10
    COMMANDER_BROADCAST = 11

class Protocol:
    @staticmethod
    def encode(msg_type: int, data_dict: Dict[str, Any]) -> bytes:
        """Encode message to bytes with header."""
        payload = json.dumps(data_dict).encode('utf-8')
        header = struct.pack('!IB', len(payload), msg_type)
        return header + payload

    @staticmethod
    def decode(raw_bytes: bytes) -> Tuple[int, Dict[str, Any]]:
        """Decode message from bytes."""
        if len(raw_bytes) < 5:
            raise ValueError("Incomplete message header")
        length, msg_type = struct.unpack_from('!IB', raw_bytes, 0)
        payload = raw_bytes[5:5+length].decode('utf-8')
        return msg_type, json.loads(payload)

    @staticmethod
    def encode_input(keys: list, mouse_aim: tuple, sequence_num: int) -> bytes:
        """Encode input message."""
        return Protocol.encode(MessageType.INPUT, {
            'keys': keys,
            'mouse_aim': mouse_aim,
            'sequence_num': sequence_num
        })

    @staticmethod
    def encode_snapshot(players: list, bots: list, bullets: list, resources: list, score: int) -> bytes:
        """Encode state snapshot."""
        return Protocol.encode(MessageType.STATE_SNAPSHOT, {
            'players': players,
            'bots': bots,
            'bullets': bullets,
            'resources': resources,
            'score': score
        })
