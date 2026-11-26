# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-bb9028b17b0b571e06c0
import math

class FormationManager:
    def __init__(self):
        pass

    def compute_slots(self, formation: str, target: tuple, bots: list, arena) -> dict:
        """
        Computes formation slots for the given bots around the target.
        Returns a dictionary mapping bot.id to a (target_x, target_z) tuple.
        """
        formation = formation.upper()
        num_bots = len(bots)
        if num_bots == 0:
            return {}

        slots = []
        if formation == "TRIANGLE":
            slots = self.triangle_slots(target, num_bots)
        elif formation == "PINCER":
            slots = self.pincer_slots(target, num_bots)
        elif formation == "CIRCLE":
            slots = self.circle_slots(target, num_bots)
        elif formation == "LINE":
            slots = self.line_slots(target, num_bots)
        elif formation == "DISPERSED":
            slots = self.circle_slots(target, num_bots, radius=30.0)
        elif formation == "CONVERGE":
            slots = [ (target[0], target[2]) for _ in range(num_bots) ]
        elif formation == "RETREATING_LINE":
            slots = []
            for b in bots:
                dx = b.x - target[0]
                dz = b.z - target[2]
                mag = math.hypot(dx, dz)
                if mag > 0:
                    slots.append((b.x + (dx/mag)*10.0, b.z + (dz/mag)*10.0))
                else:
                    slots.append((b.x, b.z))
        elif formation == "DEFENSIVE_CLUSTER":
            slots = self.circle_slots(target, num_bots, radius=3.0)
        elif formation == "INTERCEPT":
            slots = self.circle_slots(target, num_bots, radius=5.0)
        else:
            slots = self.circle_slots(target, num_bots)

        assignments = {}
        available_slots = list(slots)
        
        for bot in bots:
            if not available_slots:
                break
            closest_slot = None
            min_dist = float('inf')
            closest_idx = -1
            for i, slot in enumerate(available_slots):
                dist = math.hypot(bot.x - slot[0], bot.z - slot[1])
                if dist < min_dist:
                    min_dist = dist
                    closest_slot = slot
                    closest_idx = i
            
            if closest_slot:
                sx, sz = closest_slot
                assignments[bot.id] = (sx, sz)
                available_slots.pop(closest_idx)

        return assignments

    def triangle_slots(self, target, num_bots, radius=15.0):
        slots = []
        for i in range(num_bots):
            angle = (2 * math.pi * i / max(num_bots, 3)) - math.pi / 2
            x = target[0] + radius * math.cos(angle)
            z = target[2] + radius * math.sin(angle)
            slots.append((x, z))
        return slots

    def pincer_slots(self, target, num_bots, radius=20.0):
        slots = []
        half = num_bots // 2
        for i in range(num_bots):
            if i < half:
                angle = math.pi + (i * 0.3)
            else:
                angle = 0 + ((i - half) * 0.3)
            x = target[0] + radius * math.cos(angle)
            z = target[2] + radius * math.sin(angle)
            slots.append((x, z))
        return slots

    def circle_slots(self, target, num_bots, radius=12.0):
        slots = []
        for i in range(num_bots):
            angle = 2 * math.pi * i / num_bots
            x = target[0] + radius * math.cos(angle)
            z = target[2] + radius * math.sin(angle)
            slots.append((x, z))
        return slots

    def line_slots(self, target, num_bots, spacing=8.0, facing_angle=0):
        slots = []
        offset = -(num_bots - 1) * spacing / 2
        perp_x = math.cos(facing_angle + math.pi/2)
        perp_z = math.sin(facing_angle + math.pi/2)
        for i in range(num_bots):
            x = target[0] + (offset + i * spacing) * perp_x
            z = target[2] + (offset + i * spacing) * perp_z
            slots.append((x, z))
        return slots
