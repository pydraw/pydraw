"""STARFORGE: Citadel Defense -- A Complete Multiplayer pyDraw Showcase.

Defend the glowing Star Core against escalating waves of drones and a
multi-phase Dreadnought Boss -- solo or with up to 8 friends on a LAN!

How to run (from the repository root):

    # Player 1 hosts and plays:
    python3 -m examples.network.net_starforge

    # Friends join from other terminals or laptops on the same network:
    python3 -m examples.network.net_starforge 192.168.1.20

    # Optional dedicated headless server (no window):
    python3 -m pydraw.network examples.network.net_starforge:StarforgeRoom 5005 starforge

Controls:
    WASD / Arrows   -- Fly your ship
    Mouse           -- Aim
    Left Click      -- Fire primary weapon (hold or tap)
    Q / Right Click -- Role Special Ability (Plasma Nova / Aegis / Repair)
    Space / Shift   -- Phase Dash (teleport burst via server player.reset())
    1 / 2 / 3       -- Pick class in lobby, or drop tactical beacons in arena
    Enter           -- Launch mission from lobby / Play Again on summary

Networking features demonstrated for students:
    1. Client-owned movement (`net.mine['pos']` with Location + `angle`)
       paired with `net.smooth('pos')` and `net.smooth_angle('angle')`.
    2. Server authority (`StarforgeRoom`) owning enemies, bullets, crystals,
       hazards, Core HP, revives, and scores in `self.state` & `player.state`.
    3. `Room.accept()` clamping arena walls, pillars, and max speed.
    4. `player.reset()` both in `join()` (spawn) and mid-game (Phase Dash).
    5. `@action` dict returns (private reply to caller) vs. `self.broadcast()`
       (announcement to all) and `player.send()` (private toast).
    6. Client-side shot prediction (`data['shooter'] != net.id` gating).
    7. `net.send(..., keep=True)` + `@event('beacon')` + `clear_kept_events()`
       so map beacons replay to late joiners and clear between matches.
    8. `pydraw.Scene` flow (`LobbyScene` -> `ArenaScene` -> `SummaryScene`)
       driven by `screen.loop(60)` with automatic close cleanup.
"""

import math
import random
import sys
import time

from pydraw import (
    Color, Line, Location, Oval, Polygon, Rectangle, RoundedRectangle,
    Scene, Screen, Text,
)
from pydraw.network import Network, Room, action, event


# ============================================================================
# 1. SHARED CONSTANTS & GAME DATA
# ============================================================================
# Everything StarforgeRoom uses lives above main() so the dedicated server CLI
# (`python3 -m pydraw.network examples.network.net_starforge:StarforgeRoom`)
# loads the Room cleanly without opening a game window.

WIDTH, HEIGHT = 960, 640
HUD_HEIGHT = 58
PLAY_LEFT, PLAY_RIGHT = 16, WIDTH - 16
PLAY_TOP, PLAY_BOTTOM = HUD_HEIGHT + 16, HEIGHT - 16

CORE_POS = Location(WIDTH / 2, (PLAY_TOP + PLAY_BOTTOM) / 2)
CORE_RADIUS, CORE_MAX_HP = 34, 500
PLAYER_RADIUS, REVIVE_RADIUS = 14, 62
SOLO_REVIVE_TIME, MAX_BEACONS = 5.5, 8

# Four symmetrical cover pillars shared by server physics and client visuals.
OBSTACLES = (
    (245, 195, 72, 26),
    (643, 195, 72, 26),
    (245, 455, 72, 26),
    (643, 455, 72, 26),
)

SPAWN_RING = tuple(
    Location(
        CORE_POS.x() + math.cos(math.radians(i * 45 - 90)) * 110,
        CORE_POS.y() + math.sin(math.radians(i * 45 - 90)) * 110,
    )
    for i in range(8)
)

# TRY MODIFYING THIS: tweak class stats or add a 4th playable ship role!
ROLES = {
    'striker': {
        'label': 'Striker', 'summary': '5-Bolt Plasma Nova fan burst',
        'rgb': (56, 224, 255), 'sides': 3, 'hp': 100, 'shield': 30,
        'speed': 250.0, 'fire_cd': 0.16, 'damage': 22, 'bullet_speed': 560.0,
        'ability_name': 'Plasma Nova', 'ability_cost': 40, 'ability_cd': 2.6,
    },
    'vanguard': {
        'label': 'Vanguard', 'summary': 'Aegis shockwave clears enemy bolts',
        'rgb': (255, 196, 61), 'sides': 6, 'hp': 155, 'shield': 70,
        'speed': 205.0, 'fire_cd': 0.24, 'damage': 28, 'bullet_speed': 500.0,
        'ability_name': 'Aegis Pulse', 'ability_cost': 35, 'ability_cd': 3.2,
    },
    'medic': {
        'label': 'Medic', 'summary': 'Heals allies, Core & speeds revives',
        'rgb': (76, 232, 152), 'sides': 4, 'hp': 120, 'shield': 45,
        'speed': 230.0, 'fire_cd': 0.21, 'damage': 19, 'bullet_speed': 520.0,
        'ability_name': 'Repair Pulse', 'ability_cost': 35, 'ability_cd': 3.0,
    },
}
ROLE_ORDER = ('striker', 'vanguard', 'medic')

ENEMY_TYPES = {
    'swarmer': {'hp': 42, 'speed': 112.0, 'r': 12, 'dmg': 12, 'core_dmg': 16,
                'score': 30, 'rgb': (255, 102, 112), 'sides': 3},
    'sniper':  {'hp': 64, 'speed': 82.0, 'r': 14, 'dmg': 15, 'core_dmg': 12,
                'score': 55, 'rgb': (224, 96, 255), 'sides': 4},
    'brute':   {'hp': 150, 'speed': 62.0, 'r': 20, 'dmg': 24, 'core_dmg': 36,
                'score': 85, 'rgb': (255, 146, 56), 'sides': 5},
    'boss':    {'hp': 880, 'speed': 52.0, 'r': 34, 'dmg': 28, 'core_dmg': 45,
                'score': 500, 'rgb': (255, 52, 86), 'sides': 8},
}

WAVE_PLAN = (
    {'title': 'Wave 1: Scout Swarm',    'swarmer': 6,  'sniper': 1, 'brute': 0, 'boss': 0},
    {'title': 'Wave 2: Plasma Snipers', 'swarmer': 7,  'sniper': 4, 'brute': 1, 'boss': 0},
    {'title': 'Wave 3: Heavy Vanguard', 'swarmer': 8,  'sniper': 4, 'brute': 3, 'boss': 0},
    {'title': 'Wave 4: Citadel Siege',  'swarmer': 10, 'sniper': 6, 'brute': 4, 'boss': 0},
    {'title': 'Wave 5: DREADNOUGHT',    'swarmer': 4,  'sniper': 2, 'brute': 1, 'boss': 1},
)

BEACON_KINDS = {
    'defend':  {'label': 'DEFEND',  'rgb': (80, 210, 255)},
    'heal':    {'label': 'HEAL ME', 'rgb': (80, 238, 150)},
    'regroup': {'label': 'REGROUP', 'rgb': (255, 206, 84)},
}


# ============================================================================
# 2. PURE GEOMETRY & COLLISION HELPERS
# ============================================================================

def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def unit_vector(dx: float, dy: float) -> tuple:
    dist = math.hypot(dx, dy)
    return (0.0, -1.0) if dist < 1e-6 else (dx / dist, dy / dist)


def angle_degrees(dx: float, dy: float) -> float:
    """Convert a direction vector into pyDraw heading degrees (0 = up)."""
    return math.degrees(math.atan2(dx, -dy)) % 360.0


def heading_vector(angle: float) -> tuple:
    rad = math.radians(angle)
    return math.sin(rad), -math.cos(rad)


def circle_hits_rect(cx: float, cy: float, r: float, rect: tuple) -> bool:
    rx, ry, rw, rh = rect
    return math.hypot(cx - clamp(cx, rx, rx + rw), cy - clamp(cy, ry, ry + rh)) < r


def resolve_circle_rect(cx: float, cy: float, r: float, rect: tuple) -> tuple:
    """Push a circle cleanly out of an axis-aligned cover pillar."""
    rx, ry, rw, rh = rect
    nx, ny = clamp(cx, rx, rx + rw), clamp(cy, ry, ry + rh)
    dx, dy = cx - nx, cy - ny
    dist = math.hypot(dx, dy)
    if dist >= r:
        return cx, cy
    if dist > 1e-6:
        push = r - dist
        return cx + (dx / dist) * push, cy + (dy / dist) * push
    edges = ((abs(cx - rx), rx - r, cy), (abs(rx + rw - cx), rx + rw + r, cy),
             (abs(cy - ry), cx, ry - r), (abs(ry + rh - cy), cx, ry + rh + r))
    return min(edges, key=lambda item: item[0])[1:]


def resolve_arena_position(x: float, y: float, r: float) -> tuple:
    """Keep a ship inside the arena walls, outside pillars, and off the Core."""
    x = clamp(x, PLAY_LEFT + r, PLAY_RIGHT - r)
    y = clamp(y, PLAY_TOP + r, PLAY_BOTTOM - r)
    dx, dy = x - CORE_POS.x(), y - CORE_POS.y()
    min_core = CORE_RADIUS + r
    if math.hypot(dx, dy) < min_core:
        ux, uy = unit_vector(dx, dy)
        x, y = CORE_POS.x() + ux * min_core, CORE_POS.y() + uy * min_core
    for rect in OBSTACLES:
        x, y = resolve_circle_rect(x, y, r, rect)
    return clamp(x, PLAY_LEFT + r, PLAY_RIGHT - r), clamp(y, PLAY_TOP + r, PLAY_BOTTOM - r)


def spawn_point_for(player_id: int) -> Location:
    return SPAWN_RING[(player_id - 1) % len(SPAWN_RING)].clone()


def random_edge_spawn() -> tuple:
    side = random.randrange(4)
    if side == 0:
        return random.uniform(PLAY_LEFT + 20, PLAY_RIGHT - 20), PLAY_TOP + 10
    if side == 1:
        return random.uniform(PLAY_LEFT + 20, PLAY_RIGHT - 20), PLAY_BOTTOM - 10
    if side == 2:
        return PLAY_LEFT + 10, random.uniform(PLAY_TOP + 20, PLAY_BOTTOM - 20)
    return PLAY_RIGHT - 10, random.uniform(PLAY_TOP + 20, PLAY_BOTTOM - 20)


# ============================================================================
# 3. THE SERVER (AUTHORITATIVE ROOM)
# ============================================================================
# WHY THIS LIVES ON THE SERVER:
# One Room simulates enemies, bullets, pickups, revives, and Core HP so every
# player sees the exact same outcome -- while clients still fly smoothly by
# writing their own position into `net.mine['pos']`.

class StarforgeRoom(Room):
    """Authoritative co-op wave defense room for 1-8 players."""

    tick_rate = 30
    replication_rate = 30

    def start(self) -> None:
        # Simulate in private Python lists at full float precision, then publish
        # compact rounded snapshots into `self.state` at the end of tick().
        self._enemies, self._bullets, self._crystals, self._hazards = [], [], [], []
        self._spawn_queue, self._spawn_timer, self._wave_delay = [], 0.0, 0.0
        self._next_entity_id, self._beacon_count = 1, 0
        self._cooldowns, self._last_move = {}, {}

        self.state.update(
            phase='lobby', wave=0, wave_title='Prepare for Launch',
            core_hp=CORE_MAX_HP, core_max_hp=CORE_MAX_HP, best_wave=0,
            outcome='', enemies=[], bullets=[], crystals=[], hazards=[],
        )

    def join(self, player) -> None:
        """Seed server-managed stats (`player.state`) AND initial client-owned
        position (`player.reset`) before `Network(...)` even returns."""
        role = ROLE_ORDER[(player.id - 1) % len(ROLE_ORDER)]
        spec = ROLES[role]
        player.state.update(
            role=role, hp=spec['hp'], max_hp=spec['hp'], shield=spec['shield'],
            max_shield=spec['shield'], energy=100, score=0, kills=0,
            revives=0, downed=False, revive_pct=0,
        )
        self._cooldowns[player.id] = {'fire': 0.0, 'ability': 0.0, 'dash': 0.0}
        self._last_move[player.id] = time.perf_counter()
        player.reset(pos=spawn_point_for(player.id), angle=0.0)

    def leave(self, player) -> None:
        self._cooldowns.pop(player.id, None)
        self._last_move.pop(player.id, None)
        if not self.players and self.state.get('phase') != 'lobby':
            self._reset_to_lobby()

    # -- Movement authority (wall & speed validation) -----------------------

    def accept(self, player, proposed: dict, current: dict) -> dict:
        """Validate every client movement update before sharing it.

        Normal flight returns `proposed` untouched; wall clips, downed drift,
        or impossible jumps are corrected back to legal positions.
        """
        pos = proposed.get('pos')
        if not isinstance(pos, Location):
            return current
        if self.state['phase'] == 'playing' and player.state.get('downed'):
            return {**proposed, 'pos': current['pos'].clone()} if 'pos' in current else current

        now = time.perf_counter()
        dt = clamp(now - self._last_move.get(player.id, now), 0.016, 0.35)
        self._last_move[player.id] = now

        x, y = pos.x(), pos.y()
        prev = current.get('pos')
        if isinstance(prev, Location):
            max_step = ROLES[player.state.get('role', 'striker')]['speed'] * dt * 1.9 + 28.0
            dx, dy = x - prev.x(), y - prev.y()
            if math.hypot(dx, dy) > max_step:
                ux, uy = unit_vector(dx, dy)
                x, y = prev.x() + ux * max_step, prev.y() + uy * max_step

        cx, cy = resolve_arena_position(x, y, PLAYER_RADIUS)
        if abs(cx - pos.x()) > 0.5 or abs(cy - pos.y()) > 0.5:
            return {**proposed, 'pos': Location(round(cx, 1), round(cy, 1))}
        return proposed

    # -- Client-callable @action methods ------------------------------------

    @action
    def choose_role(self, player, role: str):
        """Select a ship class in the lobby.

        Returning a dict sends a private `networkevent` ONLY back to the caller!
        """
        if role not in ROLES:
            return {'ok': False, 'reason': f'Unknown role {role!r}.'}
        if self.state['phase'] != 'lobby':
            return {'ok': False, 'reason': 'Switch classes between missions.'}
        spec = ROLES[role]
        player.state.update(role=role, hp=spec['hp'], max_hp=spec['hp'],
                            shield=spec['shield'], max_shield=spec['shield'])
        return {'ok': True, 'role': role, 'label': spec['label']}

    @action
    def start_match(self, player):
        """Start Wave 1 from the lobby or restart from the summary screen."""
        if self.state['phase'] == 'playing':
            return {'ok': False, 'reason': 'Mission already in progress.'}
        self._begin_match()
        return {'ok': True}

    @action
    def return_to_lobby(self, player):
        if self.state['phase'] not in ('victory', 'defeat'):
            return {'ok': False, 'reason': 'Finish the current mission first.'}
        self._reset_to_lobby()
        return {'ok': True}

    @action
    def fire(self, player, target_x: float, target_y: float):
        """Fire a primary plasma bolt and broadcast the muzzle flash."""
        if (self.state['phase'] != 'playing' or player.state.get('downed')
                or not isinstance(target_x, (int, float))
                or not isinstance(target_y, (int, float))):
            return
        now, spec = time.perf_counter(), ROLES[player.state['role']]
        cds = self._cooldowns[player.id]
        origin = player.slice.get('pos')
        if now < cds['fire'] or not isinstance(origin, Location):
            return
        cds['fire'] = now + spec['fire_cd']

        ux, uy = unit_vector(target_x - origin.x(), target_y - origin.y())
        bx, by = origin.x() + ux * (PLAYER_RADIUS + 6), origin.y() + uy * (PLAYER_RADIUS + 6)
        self._spawn_bullet(team='player', owner=player.id, x=bx, y=by,
                           vx=ux * spec['bullet_speed'], vy=uy * spec['bullet_speed'],
                           dmg=spec['damage'], r=4, rgb=spec['rgb'], ttl=1.35)
        self.broadcast('shot', shooter=player.id, x=round(bx, 1), y=round(by, 1),
                       rgb=list(spec['rgb']))

    @action
    def ability(self, player, target_x: float, target_y: float):
        """Trigger the pilot's class-specific Q / right-click special."""
        if (self.state['phase'] != 'playing' or player.state.get('downed')
                or not isinstance(target_x, (int, float))
                or not isinstance(target_y, (int, float))):
            return
        now, role = time.perf_counter(), player.state['role']
        spec, cds = ROLES[role], self._cooldowns[player.id]
        origin = player.slice.get('pos')
        if now < cds['ability'] or not isinstance(origin, Location):
            return
        if player.state['energy'] < spec['ability_cost']:
            player.send('notice', text=f"Need {spec['ability_cost']} energy for {spec['ability_name']}!")
            return

        player.state['energy'] -= spec['ability_cost']
        cds['ability'] = now + spec['ability_cd']
        ox, oy = origin.x(), origin.y()

        if role == 'striker':
            # Plasma Nova: 5-bolt spread fan toward the aim cursor.
            base = angle_degrees(target_x - ox, target_y - oy)
            for offset in (-20, -10, 0, 10, 20):
                ux, uy = heading_vector(base + offset)
                self._spawn_bullet(team='player', owner=player.id,
                                   x=ox + ux * 18, y=oy + uy * 18,
                                   vx=ux * 540.0, vy=uy * 540.0,
                                   dmg=24, r=5, rgb=(120, 245, 255), ttl=1.1)
            self.broadcast('fx_ring', x=round(ox, 1), y=round(oy, 1), radius=68, rgb=[80, 235, 255])

        elif role == 'vanguard':
            # Aegis Pulse: clear enemy bolts, knock back nearby drones, refill shield.
            before = len(self._bullets)
            self._bullets = [
                b for b in self._bullets
                if not (b['team'] == 'enemy' and math.hypot(b['x'] - ox, b['y'] - oy) <= 150)
            ]
            cleared = before - len(self._bullets)
            for enemy in self._enemies:
                dx, dy = enemy['x'] - ox, enemy['y'] - oy
                if math.hypot(dx, dy) <= 150:
                    ux, uy = unit_vector(dx, dy)
                    enemy['x'], enemy['y'] = resolve_arena_position(
                        enemy['x'] + ux * 65, enemy['y'] + uy * 65, enemy['r'])
                    enemy['hp'] -= 22
            player.state['shield'] = min(player.state['max_shield'], player.state['shield'] + 35)
            player.state['score'] += cleared * 10
            self.broadcast('fx_ring', x=round(ox, 1), y=round(oy, 1), radius=150, rgb=[255, 206, 72])
            if cleared:
                player.send('notice', text=f'Aegis Pulse absorbed {cleared} enemy bolts!')

        elif role == 'medic':
            # Repair Pulse: heal allies, accelerate revives, and repair the Core.
            healed = False
            for other in self.players:
                opos = other.slice.get('pos')
                if not isinstance(opos, Location) or origin.distance(opos) > 175:
                    continue
                if other.state['downed']:
                    other.state['revive_pct'] = min(100, other.state['revive_pct'] + 55)
                    healed = True
                elif other.state['hp'] < other.state['max_hp']:
                    other.state['hp'] = min(other.state['max_hp'], other.state['hp'] + 42)
                    healed = True
                    if other.id != player.id:
                        other.send('notice', text=f'Healed by Player {player.id}!')
            if origin.distance(CORE_POS) <= 185 and self.state['core_hp'] < CORE_MAX_HP:
                self.state['core_hp'] = min(CORE_MAX_HP, self.state['core_hp'] + 45)
                healed = True
            if healed:
                player.state['score'] += 20
            self.broadcast('fx_ring', x=round(ox, 1), y=round(oy, 1), radius=175, rgb=[80, 238, 152])

    @action
    def dash(self, player, dx: float, dy: float):
        """Phase Dash: authoritative teleport via player.reset(pos=...).

        `player.reset()` snaps the pilot cleanly and automatically resets
        remote smoothing so teammates see an instant warp with no rubber-band.
        """
        if (self.state['phase'] != 'playing' or player.state.get('downed')
                or not isinstance(dx, (int, float)) or not isinstance(dy, (int, float))):
            return
        now, cds = time.perf_counter(), self._cooldowns[player.id]
        origin = player.slice.get('pos')
        if now < cds['dash'] or not isinstance(origin, Location):
            return
        if player.state['energy'] < 25:
            player.send('notice', text='Need 25 energy to Phase Dash!')
            return

        ux, uy = unit_vector(dx, dy)
        dest_x, dest_y = origin.x(), origin.y()
        for _ in range(8):
            dest_x, dest_y = resolve_arena_position(dest_x + ux * 16.0, dest_y + uy * 16.0, PLAYER_RADIUS)

        player.state['energy'] -= 25
        cds['dash'] = now + 1.15
        player.reset(pos=Location(round(dest_x, 1), round(dest_y, 1)))
        self.broadcast('dash_fx', x1=round(origin.x(), 1), y1=round(origin.y(), 1),
                       x2=round(dest_x, 1), y2=round(dest_y, 1),
                       rgb=list(ROLES[player.state['role']]['rgb']))

    # -- Event reviewer for kept tactical beacons ---------------------------

    @event('beacon')
    def review_beacon(self, player, data: dict):
        """Validate map pings sent via `net.send('beacon', keep=True)`.

        Returning a dict replaces the relayed payload; returning False drops
        invalid pings before they enter the late-joiner replay history.
        """
        kind, x, y = data.get('kind'), data.get('x'), data.get('y')
        if (self.state['phase'] != 'playing' or kind not in BEACON_KINDS
                or not isinstance(x, (int, float)) or not isinstance(y, (int, float))):
            return False
        self._beacon_count += 1
        if self._beacon_count > MAX_BEACONS * 2:
            self.clear_kept_events()
            self._beacon_count = 1
        return {
            'kind': kind, 'author': player.id,
            'x': round(clamp(x, PLAY_LEFT + 24, PLAY_RIGHT - 24), 1),
            'y': round(clamp(y, PLAY_TOP + 24, PLAY_BOTTOM - 24), 1),
        }

    # -- Match, wave, and 30 Hz simulation loop -----------------------------

    def _clear_entities(self) -> None:
        self._enemies.clear()
        self._bullets.clear()
        self._crystals.clear()
        self._hazards.clear()
        self._spawn_queue.clear()
        self.clear_kept_events()
        self._beacon_count = 0

    def _reset_to_lobby(self) -> None:
        self._clear_entities()
        self.state.update(phase='lobby', wave=0, wave_title='Prepare for Launch',
                          core_hp=CORE_MAX_HP, outcome='')
        self._publish_world()
        self.broadcast('clear_beacons')

    def _begin_match(self) -> None:
        self._clear_entities()
        for player in self.players:
            spec = ROLES[player.state['role']]
            player.state.update(
                hp=spec['hp'], max_hp=spec['hp'], shield=spec['shield'],
                max_shield=spec['shield'], energy=100, score=0, kills=0,
                revives=0, downed=False, revive_pct=0,
            )
            player.reset(pos=spawn_point_for(player.id), angle=0.0)
        self.state.update(core_hp=CORE_MAX_HP, phase='playing', outcome='')
        self.broadcast('clear_beacons')
        self._start_wave(1)

    def _start_wave(self, wave_num: int) -> None:
        plan = WAVE_PLAN[wave_num - 1]
        self.state.update(wave=wave_num, wave_title=plan['title'],
                          best_wave=max(self.state['best_wave'], wave_num))
        extra = max(0, len(self.players) - 1)
        queue = []
        for kind in ('swarmer', 'sniper', 'brute', 'boss'):
            count = plan[kind]
            if count > 0 and kind != 'boss':
                count += int(extra * (1.2 if kind == 'swarmer' else 0.5))
            queue.extend([kind] * count)
        random.shuffle(queue)
        if 'boss' in queue:
            queue.remove('boss')
            queue.insert(0, 'boss')
        self._spawn_queue, self._spawn_timer, self._wave_delay = queue, 0.7, 2.0
        self.broadcast('wave_start', wave=wave_num, title=plan['title'])

    def tick(self, dt: float) -> None:
        if self.state['phase'] != 'playing':
            return
        alive = self._alive_pilots()
        self._tick_players(dt, alive)
        self._tick_spawner(dt)
        self._tick_enemies(dt, alive)
        self._tick_bullets(dt, alive)
        self._tick_hazards(dt, alive)
        self._tick_crystals(dt, alive)
        self._check_wave_progress(dt)
        self._publish_world()

    def _alive_pilots(self) -> list:
        return [
            (p, p.slice['pos']) for p in self.players
            if not p.state['downed'] and isinstance(p.slice.get('pos'), Location)
        ]

    def _tick_players(self, dt: float, alive: list) -> None:
        solo_or_wiped = len(self.players) <= 1 or not alive
        for player in self.players:
            if not player.state['downed']:
                player.state['energy'] = min(100, round(player.state['energy'] + 16 * dt, 1))
                if player.state['shield'] < player.state['max_shield']:
                    player.state['shield'] = min(
                        player.state['max_shield'], round(player.state['shield'] + 4.0 * dt, 1))
                continue

            pos = player.slice.get('pos')
            if not isinstance(pos, Location):
                continue
            helper, rate = None, (100.0 / SOLO_REVIVE_TIME if solo_or_wiped else 0.0)
            for ally, apos in alive:
                if pos.distance(apos) <= REVIVE_RADIUS:
                    ally_rate = 65.0 if ally.state['role'] == 'medic' else 36.0
                    if ally_rate > rate:
                        rate, helper = ally_rate, ally

            delta = rate * dt if rate > 0 else -10 * dt
            player.state['revive_pct'] = clamp(round(player.state['revive_pct'] + delta, 1), 0, 100)
            if player.state['revive_pct'] >= 100:
                player.state.update(downed=False, revive_pct=0,
                                    hp=int(player.state['max_hp'] * 0.65),
                                    shield=player.state['max_shield'])
                if helper is not None:
                    helper.state['revives'] += 1
                    helper.state['score'] += 75
                    player.send('notice', text=f'Revived by Player {helper.id}!')
                    helper.send('notice', text=f'Revived Player {player.id}! +75')
                else:
                    self.state['core_hp'] = max(1, self.state['core_hp'] - 30)
                    player.reset(pos=spawn_point_for(player.id))
                    player.send('notice', text='Emergency Reboot complete (-30 Core HP)')
                self.broadcast('fx_ring', x=round(pos.x(), 1), y=round(pos.y(), 1),
                               radius=72, rgb=[90, 245, 165])

    def _tick_spawner(self, dt: float) -> None:
        if not self._spawn_queue or len(self._enemies) >= 16:
            return
        self._spawn_timer -= dt
        if self._spawn_timer <= 0:
            kind = self._spawn_queue.pop(0)
            spec = ENEMY_TYPES[kind]
            x, y = (WIDTH / 2, PLAY_TOP + 44) if kind == 'boss' else random_edge_spawn()
            scale = 1.0 + max(0, len(self.players) - 1) * (0.45 if kind == 'boss' else 0.15)
            max_hp = int(spec['hp'] * scale)
            self._enemies.append({
                'id': self._next_id(), 'kind': kind, 'x': x, 'y': y, 'r': spec['r'],
                'hp': max_hp, 'max_hp': max_hp, 'angle': 180.0,
                'fire_cd': random.uniform(1.0, 2.0), 'nova_cd': 4.5, 'spiral': 0.0,
            })
            self._spawn_timer = 1.5 if kind == 'boss' else max(0.55, 1.3 - self.state['wave'] * 0.14)

    def _tick_enemies(self, dt: float, alive: list) -> None:
        survivors = []
        for enemy in self._enemies:
            if enemy['hp'] <= 0:
                self._on_enemy_destroyed(enemy)
                continue

            spec, kind = ENEMY_TYPES[enemy['kind']], enemy['kind']
            nearest = min(
                ((math.hypot(pos.x() - enemy['x'], pos.y() - enemy['y']), pilot, pos)
                 for pilot, pos in alive),
                key=lambda item: item[0], default=None,
            )
            tx, ty = CORE_POS.x(), CORE_POS.y()
            if nearest and (kind in ('sniper', 'boss') or (kind == 'swarmer' and nearest[0] < 175)):
                tx, ty = nearest[2].x(), nearest[2].y()

            dx, dy = tx - enemy['x'], ty - enemy['y']
            dist, (ux, uy) = math.hypot(dx, dy), unit_vector(dx, dy)
            enemy['angle'] = angle_degrees(ux, uy)

            if kind == 'sniper':
                mx, my = (ux, uy) if dist > 235 else ((-ux, -uy) if dist < 175 else (-uy, ux))
            elif kind == 'boss':
                enemy['spiral'] += dt * 0.7
                gx = CORE_POS.x() + math.cos(enemy['spiral']) * 255
                gy = CORE_POS.y() + math.sin(enemy['spiral'] * 0.85) * 155
                mx, my = unit_vector(gx - enemy['x'], gy - enemy['y'])
            else:
                mx, my = ux, uy

            nx, ny = enemy['x'] + mx * spec['speed'] * dt, enemy['y'] + my * spec['speed'] * dt
            for rect in OBSTACLES:
                nx, ny = resolve_circle_rect(nx, ny, enemy['r'], rect)
            enemy['x'] = clamp(nx, PLAY_LEFT + enemy['r'], PLAY_RIGHT - enemy['r'])
            enemy['y'] = clamp(ny, PLAY_TOP + enemy['r'], PLAY_BOTTOM - enemy['r'])

            # Enemy attacks & Boss multi-phase spirals / telegraphed strikes.
            enemy['fire_cd'] -= dt
            if kind == 'sniper' and enemy['fire_cd'] <= 0 and nearest:
                enemy['fire_cd'] = 2.0
                self._spawn_bullet(team='enemy', owner=0, x=enemy['x'] + ux * 16,
                                   y=enemy['y'] + uy * 16, vx=ux * 265.0, vy=uy * 265.0,
                                   dmg=spec['dmg'], r=5, rgb=(238, 108, 255), ttl=2.4)
            elif kind == 'boss':
                if enemy['fire_cd'] <= 0:
                    enraged = enemy['hp'] < enemy['max_hp'] * 0.5
                    enemy['fire_cd'] = 0.85 if enraged else 1.25
                    spokes = 8 if enraged else 6
                    for i in range(spokes):
                        bux, buy = heading_vector(enemy['spiral'] * 90.0 + i * (360.0 / spokes))
                        self._spawn_bullet(team='enemy', owner=0,
                                           x=enemy['x'] + bux * 36, y=enemy['y'] + buy * 36,
                                           vx=bux * 215.0, vy=buy * 215.0,
                                           dmg=16, r=6, rgb=(255, 76, 98), ttl=2.8)
                enemy['nova_cd'] -= dt
                if enemy['nova_cd'] <= 0:
                    enemy['nova_cd'] = 4.6
                    self._hazards.append({
                        'id': self._next_id(), 'r': 58, 'timer': 1.25, 'max_timer': 1.25,
                        'x': clamp(tx, PLAY_LEFT + 55, PLAY_RIGHT - 55),
                        'y': clamp(ty, PLAY_TOP + 55, PLAY_BOTTOM - 55),
                    })
                    if len(self._enemies) < 10:
                        self._spawn_queue.append('swarmer')

            # Contact damage against the Star Core.
            if math.hypot(enemy['x'] - CORE_POS.x(), enemy['y'] - CORE_POS.y()) <= CORE_RADIUS + enemy['r']:
                self.state['core_hp'] = max(0, self.state['core_hp'] - spec['core_dmg'])
                self.broadcast('fx_burst', x=round(enemy['x'], 1), y=round(enemy['y'], 1),
                               rgb=[255, 110, 80], count=10)
                if kind == 'boss':
                    bux, buy = unit_vector(enemy['x'] - CORE_POS.x(), enemy['y'] - CORE_POS.y())
                    enemy['x'] = CORE_POS.x() + bux * (CORE_RADIUS + enemy['r'] + 22)
                    enemy['y'] = CORE_POS.y() + buy * (CORE_RADIUS + enemy['r'] + 22)
                else:
                    continue

            # Contact damage against pilots.
            rammed = False
            for pilot, pos in alive:
                if math.hypot(enemy['x'] - pos.x(), enemy['y'] - pos.y()) <= PLAYER_RADIUS + enemy['r']:
                    self._damage_player(pilot, spec['dmg'])
                    bux, buy = unit_vector(enemy['x'] - pos.x(), enemy['y'] - pos.y())
                    enemy['x'] = clamp(enemy['x'] + bux * 26, PLAY_LEFT + enemy['r'], PLAY_RIGHT - enemy['r'])
                    enemy['y'] = clamp(enemy['y'] + buy * 26, PLAY_TOP + enemy['r'], PLAY_BOTTOM - enemy['r'])
                    rammed = kind == 'swarmer'
                    break
            if not rammed:
                survivors.append(enemy)
        self._enemies = survivors

    def _tick_bullets(self, dt: float, alive: list) -> None:
        survivors = []
        for b in self._bullets:
            b['ttl'] -= dt
            b['x'] += b['vx'] * dt
            b['y'] += b['vy'] * dt
            if (b['ttl'] <= 0 or not (PLAY_LEFT <= b['x'] <= PLAY_RIGHT and PLAY_TOP <= b['y'] <= PLAY_BOTTOM)
                    or any(circle_hits_rect(b['x'], b['y'], b['r'], rect) for rect in OBSTACLES)):
                continue

            if b['team'] == 'player':
                hit = False
                for e in self._enemies:
                    if e['hp'] > 0 and math.hypot(b['x'] - e['x'], b['y'] - e['y']) <= e['r'] + b['r']:
                        e['hp'] -= b['dmg']
                        e['last_hit_by'] = b['owner']
                        hit = True
                        break
                if not hit:
                    survivors.append(b)
            else:
                if math.hypot(b['x'] - CORE_POS.x(), b['y'] - CORE_POS.y()) <= CORE_RADIUS + b['r']:
                    self.state['core_hp'] = max(0, self.state['core_hp'] - 10)
                    continue
                hit = False
                for pilot, pos in alive:
                    if math.hypot(b['x'] - pos.x(), b['y'] - pos.y()) <= PLAYER_RADIUS + b['r']:
                        self._damage_player(pilot, b['dmg'])
                        hit = True
                        break
                if not hit:
                    survivors.append(b)
        self._bullets = survivors

    def _tick_hazards(self, dt: float, alive: list) -> None:
        active = []
        for h in self._hazards:
            h['timer'] -= dt
            if h['timer'] > 0:
                active.append(h)
                continue
            self.broadcast('fx_ring', x=round(h['x'], 1), y=round(h['y'], 1), radius=h['r'], rgb=[255, 68, 96])
            self.broadcast('fx_burst', x=round(h['x'], 1), y=round(h['y'], 1), rgb=[255, 92, 92], count=12)
            for pilot, pos in alive:
                if math.hypot(pos.x() - h['x'], pos.y() - h['y']) <= h['r']:
                    self._damage_player(pilot, 36)
        self._hazards = active

    def _tick_crystals(self, dt: float, alive: list) -> None:
        remaining = []
        for c in self._crystals:
            c['ttl'] -= dt
            if c['ttl'] <= 0:
                continue
            picked = False
            for pilot, pos in alive:
                if math.hypot(pos.x() - c['x'], pos.y() - c['y']) <= PLAYER_RADIUS + 14:
                    pilot.state['score'] += 25
                    pilot.state['energy'] = min(100, pilot.state['energy'] + 35)
                    pilot.state['hp'] = min(pilot.state['max_hp'], pilot.state['hp'] + 14)
                    pilot.send('notice', text='Star Crystal! +25 Score, +35 Energy')
                    self.broadcast('fx_burst', x=round(c['x'], 1), y=round(c['y'], 1),
                                   rgb=[255, 224, 96], count=7)
                    picked = True
                    break
            if not picked:
                remaining.append(c)
        self._crystals = remaining

    def _damage_player(self, player, amount: int) -> None:
        if player.state['downed']:
            return
        absorbed = min(player.state['shield'], amount)
        player.state['shield'] = round(player.state['shield'] - absorbed, 1)
        player.state['hp'] = max(0, int(player.state['hp'] - (amount - absorbed)))
        if player.state['hp'] <= 0:
            player.state.update(downed=True, revive_pct=0)
            pos = player.slice.get('pos')
            if isinstance(pos, Location):
                self.broadcast('fx_burst', x=round(pos.x(), 1), y=round(pos.y(), 1),
                               rgb=[255, 160, 64], count=12)
            self.broadcast('pilot_down', player_id=player.id)

    def _on_enemy_destroyed(self, enemy: dict) -> None:
        spec = ENEMY_TYPES[enemy['kind']]
        killer = self.player(enemy.get('last_hit_by')) if enemy.get('last_hit_by') else None
        if killer is not None:
            killer.state['kills'] += 1
            killer.state['score'] += spec['score']
        self.broadcast('fx_burst', x=round(enemy['x'], 1), y=round(enemy['y'], 1),
                       rgb=list(spec['rgb']), count=16 if enemy['kind'] == 'boss' else 9)

        drops = 4 if enemy['kind'] == 'boss' else (1 if random.random() < 0.45 else 0)
        for _ in range(drops):
            if len(self._crystals) >= 12:
                break
            cx, cy = resolve_arena_position(
                enemy['x'] + random.uniform(-18, 18), enemy['y'] + random.uniform(-18, 18), 10)
            self._crystals.append({'id': self._next_id(), 'x': cx, 'y': cy, 'ttl': 16.0})

    def _check_wave_progress(self, dt: float) -> None:
        if self.state['core_hp'] <= 0:
            self.state.update(phase='defeat', outcome='The Star Core fell!')
            self._enemies.clear()
            self._bullets.clear()
            self._hazards.clear()
            self.broadcast('match_end', victory=False)
            return
        if self._spawn_queue or self._enemies:
            return
        self._wave_delay -= dt
        if self._wave_delay > 0:
            return
        next_wave = self.state['wave'] + 1
        if next_wave > len(WAVE_PLAN):
            self.state.update(phase='victory', outcome='Dreadnought destroyed -- Citadel saved!')
            for player in self.players:
                player.state['score'] += 250
            self.broadcast('match_end', victory=True)
        else:
            self.state['core_hp'] = min(CORE_MAX_HP, self.state['core_hp'] + 65)
            self._start_wave(next_wave)

    def _spawn_bullet(self, *, team, owner, x, y, vx, vy, dmg, r, rgb, ttl) -> None:
        if len(self._bullets) < 44:
            self._bullets.append({
                'id': self._next_id(), 'team': team, 'owner': owner, 'x': x, 'y': y,
                'vx': vx, 'vy': vy, 'dmg': dmg, 'r': r, 'rgb': list(rgb), 'ttl': ttl,
            })

    def _publish_world(self) -> None:
        self.state['enemies'] = [
            {'id': e['id'], 'kind': e['kind'], 'x': round(e['x'], 1), 'y': round(e['y'], 1),
             'hp': int(e['hp']), 'max_hp': e['max_hp'], 'r': e['r'], 'angle': round(e['angle'], 1)}
            for e in self._enemies
        ]
        self.state['bullets'] = [
            {'id': b['id'], 'x': round(b['x'], 1), 'y': round(b['y'], 1), 'r': b['r'], 'rgb': b['rgb']}
            for b in self._bullets
        ]
        self.state['crystals'] = [
            {'id': c['id'], 'x': round(c['x'], 1), 'y': round(c['y'], 1)} for c in self._crystals
        ]
        self.state['hazards'] = [
            {'id': h['id'], 'x': round(h['x'], 1), 'y': round(h['y'], 1), 'r': h['r'],
             'pct': round(1.0 - max(0.0, h['timer']) / h['max_timer'], 2)}
            for h in self._hazards
        ]

    def _next_id(self) -> int:
        value = self._next_entity_id
        self._next_entity_id += 1
        return value


# ============================================================================
# 4. CLIENT VISUAL EFFECTS & REUSABLE SPRITES (100% LOCAL)
# ============================================================================
# WHY VFX LIVE ON THE CLIENT:
# Rather than replicating 40 spark positions every tick, the server sends one
# tiny event (`fx_burst`) and each client animates its own particles at 60 FPS.

def rgb_color(rgb) -> Color:
    return Color(int(rgb[0]), int(rgb[1]), int(rgb[2]))


class EffectsLayer:
    """Short-lived local particles, shockwave rings, and dash trails."""

    MAX_PARTICLES = 42

    def __init__(self, screen: Screen):
        self.screen = screen
        self._particles, self._rings, self._trails = [], [], []

    def spawn_burst(self, x: float, y: float, rgb, count: int = 8) -> None:
        color = rgb_color(rgb)
        for _ in range(count):
            if len(self._particles) >= self.MAX_PARTICLES:
                self._particles.pop(0)[0].remove()
            ang, spd, sz = random.uniform(0, math.tau), random.uniform(45, 165), random.randint(4, 7)
            dot = Oval(self.screen, x - sz / 2, y - sz / 2, sz, sz, color)
            self._particles.append([dot, math.cos(ang) * spd, math.sin(ang) * spd,
                                    0.0, random.uniform(0.22, 0.44)])

    def spawn_ring(self, x: float, y: float, radius: float, rgb) -> None:
        ring = Oval(self.screen, x - 8, y - 8, 16, 16, Color.NONE, border=rgb_color(rgb), fill=False)
        ring.border(rgb_color(rgb), width=3)
        self._rings.append([ring, x, y, radius, 0.0, 0.36])

    def spawn_dash_trail(self, x1: float, y1: float, x2: float, y2: float, rgb) -> None:
        line = Line(self.screen, x1, y1, x2, y2, color=rgb_color(rgb), thickness=4, dashes=(6, 4))
        self._trails.append([line, 0.0, 0.28])
        self.spawn_burst(x2, y2, rgb, count=6)

    def update(self, dt: float) -> None:
        alive_p = []
        for item in self._particles:
            item[3] += dt
            if item[3] >= item[4]:
                item[0].remove()
            else:
                item[0].move(item[1] * dt, item[2] * dt)
                alive_p.append(item)
        self._particles = alive_p

        alive_r = []
        for item in self._rings:
            item[4] += dt
            if item[4] >= item[5]:
                item[0].remove()
            else:
                d = max(12.0, item[3] * 2.0 * (item[4] / item[5]))
                item[0].width(d)
                item[0].height(d)
                item[0].center(item[1], item[2])
                alive_r.append(item)
        self._rings = alive_r

        alive_t = []
        for item in self._trails:
            item[1] += dt
            if item[1] >= item[2]:
                item[0].remove()
            else:
                alive_t.append(item)
        self._trails = alive_t


class ShipSprite:
    """Reusable multi-part ship sprite for either your ship or a teammate."""

    def __init__(self, screen: Screen, pid: int, is_me: bool, role: str):
        self.pid, self.is_me, self.role = pid, is_me, role
        spec = ROLES[role]
        self.revive_ring = Oval(screen, 0, 0, REVIVE_RADIUS * 2, REVIVE_RADIUS * 2,
                                Color.NONE, border=Color(255, 196, 64), fill=False, visible=False)
        self.revive_ring.border(Color(255, 196, 64), width=2)
        self.shield_ring = Oval(screen, 0, 0, 38, 38, Color.NONE,
                                border=Color(110, 225, 255), fill=False)
        self.shield_ring.border(Color(110, 225, 255), width=2)
        self.hull = Polygon(screen, spec['sides'], 0, 0, 28, 28, rgb_color(spec['rgb']),
                            border=Color('white') if is_me else Color(25, 35, 58))
        self.nose = Oval(screen, 0, 0, 6, 6, Color('white'))
        self.hp_bg = Rectangle(screen, 0, 0, 36, 4, Color(34, 42, 62))
        self.hp_bar = Rectangle(screen, 0, 0, 36, 4, Color(80, 238, 152))
        self.label = Text(screen, f'P{pid} (YOU)' if is_me else f'P{pid}', 0, 0,
                          color=Color('white') if is_me else Color(175, 195, 225), size=11)

    def sync(self, entity) -> None:
        pos = entity.get('pos')
        if not isinstance(pos, Location):
            return
        x, y, angle = pos.x(), pos.y(), entity.get('angle', 0.0)
        role = entity.get('role', self.role)
        if role in ROLES:
            self.role = role

        self.hull.center(x, y)
        self.hull.rotation(angle)
        ux, uy = heading_vector(angle)
        self.nose.center(x + ux * 11, y + uy * 11)

        if entity.get('downed'):
            pct = entity.get('revive_pct', 0)
            self.hull.color(Color(150, 95, 70))
            self.shield_ring.visible(False)
            self.revive_ring.visible(True)
            self.revive_ring.center(x, y)
            self.hp_bar.width(max(1, 36 * (pct / 100.0)))
            self.hp_bar.color(Color(255, 200, 64))
            self.label.text(f'SOS {int(pct)}%')
        else:
            ratio = clamp(entity.get('hp', 100) / max(1, entity.get('max_hp', 100)), 0.0, 1.0)
            self.hull.color(rgb_color(ROLES[self.role]['rgb']))
            self.revive_ring.visible(False)
            has_shield = entity.get('shield', 0) > 4
            self.shield_ring.visible(has_shield)
            if has_shield:
                self.shield_ring.center(x, y)
            self.hp_bar.width(max(1, 36 * ratio))
            self.hp_bar.color(Color(80, 238, 152) if ratio > 0.4 else Color(255, 92, 92))
            self.label.text(f'P{self.pid} (YOU)' if self.is_me else f'P{self.pid}')

        self.hp_bg.moveto(x - 18, y - 28)
        self.hp_bar.moveto(x - 18, y - 28)
        self.label.moveto(x - 22, y + 18)

    def remove(self) -> None:
        for obj in (self.revive_ring, self.shield_ring, self.hull,
                    self.nose, self.hp_bg, self.hp_bar, self.label):
            obj.remove()


class EnemySprite:
    """Reusable enemy polygon + health bar (plus outer halo for the Boss)."""

    def __init__(self, screen: Screen, data: dict):
        spec, r = ENEMY_TYPES[data['kind']], data['r']
        is_boss = data['kind'] == 'boss'
        self.bar_w = 88 if is_boss else 28
        self.halo = None
        if is_boss:
            self.halo = Oval(screen, 0, 0, r * 2.5, r * 2.5, Color.NONE,
                             border=Color(255, 72, 102), fill=False)
            self.halo.border(Color(255, 72, 102), width=3)
        self.body = Polygon(screen, spec['sides'], 0, 0, r * 2, r * 2,
                            rgb_color(spec['rgb']), border=Color(255, 220, 225))
        self.hp_bg = Rectangle(screen, 0, 0, self.bar_w, 5 if is_boss else 3, Color(40, 24, 34))
        self.hp_bar = Rectangle(screen, 0, 0, self.bar_w, 5 if is_boss else 3, rgb_color(spec['rgb']))
        self.sync(data)

    def sync(self, data: dict) -> None:
        x, y, r = data['x'], data['y'], data['r']
        self.body.center(x, y)
        self.body.rotation(data['angle'])
        if self.halo is not None:
            self.halo.center(x, y)
        ratio = clamp(data['hp'] / max(1, data['max_hp']), 0.0, 1.0)
        self.hp_bg.moveto(x - self.bar_w / 2, y - r - 12)
        self.hp_bar.moveto(x - self.bar_w / 2, y - r - 12)
        self.hp_bar.width(max(1, self.bar_w * ratio))

    def remove(self) -> None:
        for obj in (self.halo, self.body, self.hp_bg, self.hp_bar):
            if obj is not None:
                obj.remove()


class ClientSession:
    """Shared session state carried across Lobby -> Arena -> Summary Scenes."""

    def __init__(self, net: Network, host: str):
        self.net, self.host = net, host
        self.beacons, self.disconnect_reason = [], None
        self.stars = [
            (random.uniform(12, WIDTH - 12), random.uniform(12, HEIGHT - 12),
             random.choice((2, 2, 3)), random.choice(((95, 115, 165), (150, 175, 225), (210, 230, 255))))
            for _ in range(55)
        ]

    def draw_starfield(self, screen: Screen) -> None:
        for sx, sy, sz, rgb in self.stars:
            Oval(screen, sx, sy, sz, sz, rgb_color(rgb))

    def record_beacon(self, data: dict) -> None:
        self.beacons.append(dict(data))
        if len(self.beacons) > MAX_BEACONS:
            self.beacons.pop(0)


# ============================================================================
# 5. SCENES (LOBBY -> ARENA -> SUMMARY)
# ============================================================================

class LobbyScene(Scene):
    """Interactive Hangar & Class Select screen."""

    def __init__(self, session: ClientSession):
        super().__init__()
        self.session, self.net = session, session.net
        self.cards, self.pulse = {}, 0.0
        self.launch_btn = self.roster_text = self.status_text = self.emblem = None

    def start(self) -> None:
        screen = self.screen()
        screen.color(Color(10, 14, 28))
        self.session.draw_starfield(screen)

        self.emblem = Polygon(screen, 6, WIDTH / 2 - 26, 26, 52, 52,
                              Color(46, 195, 255), border=Color('white'))
        Text(screen, 'STARFORGE: CITADEL DEFENSE', WIDTH / 2 - 235, 92,
             color=Color('white'), size=28, bold=True)
        Text(screen, f'Connected as Player {self.net.id}   |   Host: {self.session.host}',
             WIDTH / 2 - 175, 132, color=Color(145, 175, 220), size=14)

        card_w, card_h = 264, 186
        start_x = (WIDTH - (card_w * 3 + 36)) / 2
        for i, role_key in enumerate(ROLE_ORDER):
            spec, accent = ROLES[role_key], rgb_color(ROLES[role_key]['rgb'])
            cx, cy = start_x + i * (card_w + 18), 178
            panel = RoundedRectangle(screen, cx, cy, card_w, card_h,
                                     Color(20, 28, 52), border=accent, radius=14)
            Polygon(screen, spec['sides'], cx + 22, cy + 20, 34, 34, accent, border=Color('white'))
            Text(screen, f"[{i + 1}] {spec['label']}", cx + 68, cy + 24,
                 color=Color('white'), size=18, bold=True)
            Text(screen, f"HP {spec['hp']}   Shield {spec['shield']}   Speed {int(spec['speed'])}",
                 cx + 20, cy + 72, color=Color(180, 200, 232), size=12)
            Text(screen, f"Special (Q): {spec['ability_name']}", cx + 20, cy + 102,
                 color=accent, size=13, bold=True)
            Text(screen, spec['summary'], cx + 20, cy + 128, color=Color(150, 170, 205), size=11)
            self.cards[role_key] = panel

        RoundedRectangle(screen, 90, 392, 460, 150, Color(16, 22, 42),
                         border=Color(60, 82, 130), radius=12)
        Text(screen, 'SQUAD ROSTER (LIVE)', 110, 404, color=Color(135, 195, 255), size=13, bold=True)
        self.roster_text = Text(screen, '', 110, 430, color=Color('white'), size=13)

        self.launch_btn = RoundedRectangle(screen, 590, 398, 280, 64,
                                           Color(42, 185, 135), border=Color('white'), radius=14)
        Text(screen, 'LAUNCH MISSION  [ENTER]', 616, 420, color=Color('white'), size=16, bold=True)
        Text(screen, 'WASD Move  |  Click Fire  |  Q Special\nSpace Dash  |  1-3 Map Beacons in Arena',
             592, 480, color=Color(150, 172, 210), size=12)
        self.status_text = Text(screen, 'Click a class card or press 1/2/3, then Launch!',
                                90, 566, color=Color(255, 215, 110), size=14)

    def update(self, dt: float) -> None:
        if not self.net.connected():
            self.status_text.text(f'Disconnected: {self.session.disconnect_reason or "host closed"}')
            return
        phase = self.net.state.get('phase')
        if phase == 'playing':
            self.goto(ArenaScene(self.session))
            return
        if phase in ('victory', 'defeat'):
            self.goto(SummaryScene(self.session))
            return

        self.pulse += dt
        self.emblem.rotation((self.pulse * 40) % 360)
        my_role = self.net.mine.get('role', 'striker')
        for key, panel in self.cards.items():
            selected = key == my_role
            panel.color(Color(32, 48, 86) if selected else Color(20, 28, 52))
            panel.border(Color('white') if selected else rgb_color(ROLES[key]['rgb']),
                         width=3 if selected else 1)

        lines = [f"Player {self.net.id} (you)  --  {ROLES[my_role]['label']}"]
        for pid, entity in self.net.others():
            lines.append(f"Player {pid}  --  {ROLES.get(entity.get('role', 'striker'), ROLES['striker'])['label']}")
        self.roster_text.text('\n'.join(lines[:6]))

    def mousedown(self, location: Location, button: int) -> None:
        if button != 1 or not self.net.connected():
            return
        for key, panel in self.cards.items():
            if panel.contains(location):
                self.net.call('choose_role', role=key)
                return
        if self.launch_btn.contains(location):
            self.net.call('start_match')

    def keydown(self, key) -> None:
        name = str(key)
        if name == 'escape':
            self.net.close()
            self.screen().exit()
        elif name in ('1', '2', '3') and self.net.connected():
            self.net.call('choose_role', role=ROLE_ORDER[int(name) - 1])
        elif name in ('return', 'enter', 'space') and self.net.connected():
            self.net.call('start_match')

    def networkevent(self, name: str, data: dict, sender) -> None:
        if name == 'choose_role':
            # Private reply returned directly from @action choose_role!
            self.status_text.text(
                f"Selected {data['label']}! Ready for launch." if data.get('ok')
                else data.get('reason', 'Could not switch class.')
            )
        elif name == 'beacon':
            self.session.record_beacon(data)
        elif name == 'clear_beacons':
            self.session.beacons.clear()

    def playerjoin(self, pid: int) -> None:
        self.status_text.text(f'Player {pid} entered the hangar!')

    def playerquit(self, pid: int) -> None:
        self.status_text.text(f'Player {pid} left the hangar.')

    def disconnected(self, reason: str) -> None:
        self.session.disconnect_reason = reason


class ArenaScene(Scene):
    """Live multiplayer combat arena with pooled sprites and local VFX."""

    def __init__(self, session: ClientSession):
        super().__init__()
        self.session, self.net = session, session.net
        self.held, self.firing, self.local_fire_cd, self.clock = set(), False, 0.0, 0.0
        self.mouse_pos = Location(WIDTH / 2, HEIGHT / 2 - 120)
        self.other_sprites, self.enemy_sprites = {}, {}
        self.bullet_sprites, self.crystal_sprites, self.hazard_sprites = {}, {}, {}
        self.beacon_sprites = []
        self.toast_timer = self.banner_timer = 0.0

    def start(self) -> None:
        screen = self.screen()
        screen.color(Color(10, 14, 28))
        self.session.draw_starfield(screen)

        Rectangle(screen, PLAY_LEFT, PLAY_TOP, PLAY_RIGHT - PLAY_LEFT, PLAY_BOTTOM - PLAY_TOP,
                  Color.NONE, border=Color(40, 62, 108), fill=False)
        for radius in (110, 220):
            ring = Oval(screen, CORE_POS.x() - radius, CORE_POS.y() - radius,
                        radius * 2, radius * 2, Color.NONE, border=Color(22, 34, 62), fill=False)
            ring.border(Color(22, 34, 62), width=1)
        for rx, ry, rw, rh in OBSTACLES:
            RoundedRectangle(screen, rx, ry, rw, rh, Color(28, 42, 74),
                             border=Color(88, 138, 215), radius=8)

        self.core_outer = Polygon(screen, 6, CORE_POS.x() - CORE_RADIUS, CORE_POS.y() - CORE_RADIUS,
                                  CORE_RADIUS * 2, CORE_RADIUS * 2, Color(38, 178, 255), border=Color('white'))
        Oval(screen, CORE_POS.x() - 15, CORE_POS.y() - 15, 30, 30, Color(210, 248, 255))

        Rectangle(screen, 0, 0, WIDTH, HUD_HEIGHT, Color(14, 20, 38), border=Color(44, 66, 112))
        self.wave_text = Text(screen, 'Wave 1', 16, 10, color=Color('white'), size=16, bold=True)
        Text(screen, 'CORE', 270, 10, color=Color(135, 205, 255), size=11, bold=True)
        Rectangle(screen, 270, 27, 210, 14, Color(32, 42, 66), border=Color(70, 95, 145))
        self.core_bar = Rectangle(screen, 272, 29, 206, 10, Color(56, 215, 255))
        Text(screen, 'ENERGY (Q / SPACE)', 510, 10, color=Color(255, 215, 105), size=11, bold=True)
        Rectangle(screen, 510, 27, 150, 14, Color(32, 42, 66), border=Color(70, 95, 145))
        self.energy_bar = Rectangle(screen, 512, 29, 146, 10, Color(255, 204, 72))
        self.hud_stats = Text(screen, '', 16, 33, color=Color(165, 190, 225), size=12)
        self.board_text = Text(screen, '', 690, 8, color=Color(225, 235, 255), size=11)
        self.banner_text = Text(screen, '', WIDTH / 2 - 150, 92, color=Color(255, 232, 130), size=22, bold=True)
        self.toast_text = Text(screen, 'Defend the Star Core!  Q: Special  Space: Dash  1-3: Beacon',
                               20, HEIGHT - 28, color=Color(180, 215, 255), size=12)
        self.toast_timer = 5.0

        self.effects = EffectsLayer(screen)
        self.my_sprite = ShipSprite(screen, self.net.id, True, self.net.mine.get('role', 'striker'))
        self._rebuild_beacons()

    def update(self, dt: float) -> None:
        if not self.net.connected():
            self._show_toast(f'Disconnected: {self.session.disconnect_reason or "connection lost"}', 99)
            return
        phase = self.net.state.get('phase')
        if phase in ('victory', 'defeat'):
            self.goto(SummaryScene(self.session))
            return
        if phase == 'lobby':
            self.goto(LobbyScene(self.session))
            return

        self.clock += dt
        self._drive_local_ship(dt)
        self._sync_core()
        self._sync_world()
        self._sync_hud(dt)
        self.effects.update(dt)

    def _drive_local_ship(self, dt: float) -> None:
        pos = self.net.mine.get('pos')
        if not isinstance(pos, Location):
            return
        downed = self.net.mine.get('downed', False)
        spec = ROLES[self.net.mine.get('role', 'striker')]
        self.net.mine['angle'] = angle_degrees(self.mouse_pos.x() - pos.x(), self.mouse_pos.y() - pos.y())

        if not downed:
            mx, my = self._move_input()
            if mx or my:
                ux, uy = unit_vector(mx, my)
                nx, ny = resolve_arena_position(pos.x() + ux * spec['speed'] * dt,
                                                pos.y() + uy * spec['speed'] * dt, PLAYER_RADIUS)
                # Copy-on-assign reminder: assign a new Location (or call
                # net.mine['pos'].move(...)) so pyDraw replicates the move.
                self.net.mine['pos'] = Location(nx, ny)

        if self.local_fire_cd > 0:
            self.local_fire_cd = max(0.0, self.local_fire_cd - dt)
        if self.firing and not downed and self.local_fire_cd <= 0:
            self._fire_once()

    def _move_input(self) -> tuple:
        mx = (-1 if ('a' in self.held or 'left' in self.held) else 0) + (
            1 if ('d' in self.held or 'right' in self.held) else 0)
        my = (-1 if ('w' in self.held or 'up' in self.held) else 0) + (
            1 if ('s' in self.held or 'down' in self.held) else 0)
        return mx, my

    def _fire_once(self) -> None:
        pos = self.net.mine.get('pos')
        if not isinstance(pos, Location):
            return
        spec = ROLES[self.net.mine.get('role', 'striker')]
        self.local_fire_cd = spec['fire_cd']
        tx, ty = self.mouse_pos.x(), self.mouse_pos.y()
        # Client-side prediction: show our own muzzle flash immediately;
        # `networkevent` skips our own shot when the server broadcast arrives.
        ux, uy = unit_vector(tx - pos.x(), ty - pos.y())
        self.effects.spawn_burst(pos.x() + ux * 18, pos.y() + uy * 18, spec['rgb'], count=3)
        self.net.call('fire', target_x=round(tx, 1), target_y=round(ty, 1))

    @staticmethod
    def _sync_pool(pool: dict, items, create_fn, update_fn, remove_fn=None) -> None:
        """Reuse pyDraw shapes by ID instead of recreating them every frame."""
        live = set()
        for key, data in items:
            live.add(key)
            if key not in pool:
                pool[key] = create_fn(key, data)
            else:
                update_fn(pool[key], data)
        for key in list(pool):
            if key not in live:
                obj = pool.pop(key)
                (remove_fn or (lambda item: item.remove()))(obj)

    def _sync_core(self) -> None:
        ratio = clamp(self.net.state.get('core_hp', CORE_MAX_HP) / max(1, CORE_MAX_HP), 0.0, 1.0)
        color = Color(38, 178, 255) if ratio > 0.5 else (Color(255, 178, 56) if ratio > 0.25 else Color(255, 68, 86))
        self.core_outer.rotation((self.clock * 28) % 360)
        self.core_outer.color(color)
        self.core_bar.width(max(1, 206 * ratio))
        self.core_bar.color(color)

    def _sync_world(self) -> None:
        screen = self.screen()
        self.my_sprite.sync(self.net.mine)
        def make_other(pid, entity):
            sprite = ShipSprite(screen, pid, False, entity.get('role', 'striker'))
            sprite.sync(entity)
            return sprite

        self._sync_pool(
            self.other_sprites, list(self.net.others()),
            make_other, lambda sprite, e: sprite.sync(e),
        )

        self._sync_pool(
            self.enemy_sprites, ((e['id'], e) for e in self.net.state.get('enemies', ())),
            lambda _id, d: EnemySprite(screen, d),
            lambda sprite, d: sprite.sync(d),
        )
        self._sync_pool(
            self.bullet_sprites, ((b['id'], b) for b in self.net.state.get('bullets', ())),
            lambda _id, d: Oval(screen, d['x'] - d['r'], d['y'] - d['r'],
                                d['r'] * 2, d['r'] * 2, rgb_color(d['rgb'])),
            lambda dot, d: dot.center(d['x'], d['y']),
        )
        self._sync_pool(
            self.crystal_sprites, ((c['id'], c) for c in self.net.state.get('crystals', ())),
            lambda _id, d: Polygon(screen, 4, d['x'] - 8, d['y'] - 8, 16, 16,
                                   Color(255, 224, 92), border=Color('white')),
            lambda gem, d: (gem.center(d['x'], d['y']),
                            gem.rotation((self.clock * 120 + d['id'] * 35) % 360)),
        )

        def make_hazard(_id, d):
            outer = Oval(screen, d['x'] - d['r'], d['y'] - d['r'], d['r'] * 2, d['r'] * 2,
                         Color.NONE, border=Color(255, 70, 90), fill=False)
            outer.border(Color(255, 70, 90), width=2)
            inner = Oval(screen, d['x'] - 4, d['y'] - 4, 8, 8, Color(255, 70, 90), border=Color.NONE)
            return outer, inner

        def update_hazard(pair, d):
            outer, inner = pair
            outer.center(d['x'], d['y'])
            fill_d = max(8.0, d['r'] * 2.0 * d['pct'])
            inner.width(fill_d)
            inner.height(fill_d)
            inner.center(d['x'], d['y'])

        self._sync_pool(
            self.hazard_sprites, ((h['id'], h) for h in self.net.state.get('hazards', ())),
            make_hazard, update_hazard, lambda pair: (pair[0].remove(), pair[1].remove()),
        )

    def _sync_hud(self, dt: float) -> None:
        self.wave_text.text(self.net.state.get('wave_title', ''))
        self.energy_bar.width(max(1, 146 * clamp(self.net.mine.get('energy', 0) / 100.0, 0.0, 1.0)))
        role = self.net.mine.get('role', 'striker')
        self.hud_stats.text(
            f"{ROLES[role]['label']}  |  HP {self.net.mine.get('hp', 0)}  "
            f"Shield {int(self.net.mine.get('shield', 0))}  |  Score {self.net.mine.get('score', 0)}"
        )
        rows = [(self.net.mine.get('score', 0), self.net.mine.get('kills', 0), self.net.id)]
        rows.extend((e.get('score', 0), e.get('kills', 0), pid) for pid, e in self.net.others())
        rows.sort(key=lambda item: (-item[0], item[2]))
        self.board_text.text('\n'.join(
            f"#{i} P{pid}{'*' if pid == self.net.id else ''}  {score} pts ({kills}K)"
            for i, (score, kills, pid) in enumerate(rows[:3], 1)
        ))
        if self.banner_timer > 0:
            self.banner_timer -= dt
            if self.banner_timer <= 0:
                self.banner_text.text('')
        if self.toast_timer > 0:
            self.toast_timer -= dt
            if self.toast_timer <= 0:
                self.toast_text.text('')

    def _rebuild_beacons(self) -> None:
        for ring, label in self.beacon_sprites:
            ring.remove()
            label.remove()
        self.beacon_sprites.clear()
        for data in self.session.beacons:
            spec = BEACON_KINDS.get(data.get('kind'))
            if spec is None:
                continue
            bx, by, color = data['x'], data['y'], rgb_color(spec['rgb'])
            ring = Oval(self.screen(), bx - 14, by - 14, 28, 28, Color.NONE, border=color, fill=False)
            ring.border(color, width=2)
            label = Text(self.screen(), f"{spec['label']} (P{data.get('author', '?')})",
                         bx - 34, by - 30, color=color, size=10, bold=True)
            self.beacon_sprites.append((ring, label))

    def _show_toast(self, message: str, duration: float = 3.2) -> None:
        self.toast_text.text(message)
        self.toast_timer = duration

    def mousemove(self, location: Location) -> None:
        self.mouse_pos = location

    def mousedrag(self, location: Location, button: int) -> None:
        self.mouse_pos = location

    def mousedown(self, location: Location, button: int) -> None:
        self.mouse_pos = location
        if not self.net.connected():
            return
        if button == 1:
            self.firing = True
            if not self.net.mine.get('downed') and self.local_fire_cd <= 0:
                self._fire_once()
        elif button == 3:
            self.net.call('ability', target_x=round(location.x(), 1), target_y=round(location.y(), 1))

    def mouseup(self, location: Location, button: int) -> None:
        if button == 1:
            self.firing = False

    def keydown(self, key) -> None:
        name = str(key)
        self.held.add(name)
        if name == 'escape':
            self.net.close()
            self.screen().exit()
            return
        if not self.net.connected():
            return
        if name == 'q':
            self.net.call('ability', target_x=round(self.mouse_pos.x(), 1),
                          target_y=round(self.mouse_pos.y(), 1))
        elif name in ('space', 'shift_l', 'shift_r'):
            mx, my = self._move_input()
            if mx == 0 and my == 0:
                pos = self.net.mine.get('pos', CORE_POS)
                mx, my = self.mouse_pos.x() - pos.x(), self.mouse_pos.y() - pos.y()
            self.net.call('dash', dx=mx, dy=my)
        elif name in ('1', '2', '3'):
            kind = ('defend', 'heal', 'regroup')[int(name) - 1]
            payload = {
                'kind': kind, 'author': self.net.id,
                'x': round(clamp(self.mouse_pos.x(), PLAY_LEFT + 24, PLAY_RIGHT - 24), 1),
                'y': round(clamp(self.mouse_pos.y(), PLAY_TOP + 24, PLAY_BOTTOM - 24), 1),
            }
            self.session.record_beacon(payload)
            self._rebuild_beacons()
            self.net.send('beacon', keep=True, kind=kind, x=payload['x'], y=payload['y'])

    def keyup(self, key) -> None:
        self.held.discard(str(key))

    def networkevent(self, name: str, data: dict, sender) -> None:
        if name == 'shot' and data.get('shooter') != self.net.id:
            self.effects.spawn_burst(data['x'], data['y'], data['rgb'], count=3)
        elif name == 'fx_burst':
            self.effects.spawn_burst(data['x'], data['y'], data['rgb'], count=data.get('count', 8))
        elif name == 'fx_ring':
            self.effects.spawn_ring(data['x'], data['y'], data['radius'], data['rgb'])
        elif name == 'dash_fx':
            self.effects.spawn_dash_trail(data['x1'], data['y1'], data['x2'], data['y2'], data['rgb'])
        elif name == 'wave_start':
            self.banner_text.text(data.get('title', f"Wave {data.get('wave', '')}"))
            self.banner_timer = 2.6
        elif name == 'pilot_down':
            self._show_toast(f"Player {data.get('player_id')} is DOWN! Fly into their gold ring to revive!", 4.5)
        elif name == 'notice':
            self._show_toast(data.get('text', ''), 3.0)
        elif name == 'beacon':
            self.session.record_beacon(data)
            self._rebuild_beacons()
            label = BEACON_KINDS.get(data.get('kind'), {}).get('label', 'PING')
            self._show_toast(f"Player {data.get('author', sender)} pinged: {label}!", 2.5)
        elif name == 'clear_beacons':
            self.session.beacons.clear()
            self._rebuild_beacons()

    def playerjoin(self, pid: int) -> None:
        self._show_toast(f'Player {pid} warped into the sector!', 3.0)

    def playerquit(self, pid: int) -> None:
        if pid in self.other_sprites:
            self.other_sprites.pop(pid).remove()
        self._show_toast(f'Player {pid} left the mission.', 3.0)

    def disconnected(self, reason: str) -> None:
        self.session.disconnect_reason = reason


class SummaryScene(Scene):
    """Post-mission Victory / Defeat scoreboard with Play Again & Hangar options."""

    def __init__(self, session: ClientSession):
        super().__init__()
        self.session, self.net = session, session.net
        self.retry_btn = self.lobby_btn = None

    def start(self) -> None:
        screen = self.screen()
        screen.color(Color(10, 14, 28))
        self.session.draw_starfield(screen)

        victory = self.net.state.get('phase') == 'victory'
        accent = Color(80, 238, 152) if victory else Color(255, 86, 102)
        Text(screen, 'CITADEL SAVED!' if victory else 'STAR CORE LOST',
             WIDTH / 2 - 145, 58, color=accent, size=34, bold=True)
        Text(screen, self.net.state.get('outcome', ''), WIDTH / 2 - 175, 110,
             color=Color(200, 215, 240), size=16)
        Text(screen, f"Reached Wave {self.net.state.get('wave', 1)} of {len(WAVE_PLAN)}   "
                     f"|   Best Wave: {self.net.state.get('best_wave', 1)}",
             WIDTH / 2 - 165, 142, color=Color(150, 178, 220), size=13)

        RoundedRectangle(screen, 140, 188, 680, 250, Color(18, 26, 48), border=accent, radius=14)
        Text(screen, 'MISSION LEADERBOARD', 168, 206, color=accent, size=14, bold=True)

        rows = [(self.net.mine.get('score', 0), self.net.mine.get('kills', 0),
                 self.net.mine.get('revives', 0), self.net.mine.get('role', 'striker'), self.net.id)]
        rows.extend((e.get('score', 0), e.get('kills', 0), e.get('revives', 0),
                     e.get('role', 'striker'), pid) for pid, e in self.net.others())
        rows.sort(key=lambda item: (-item[0], item[4]))

        for rank, (score, kills, revives, role, pid) in enumerate(rows[:6], 1):
            crown = 'MVP ' if rank == 1 else f'#{rank}  '
            you = ' (YOU)' if pid == self.net.id else ''
            role_label = ROLES.get(role, ROLES['striker'])['label']
            Text(screen,
                 f"{crown} Player {pid}{you:<6}   {role_label:<9}   "
                 f"Score: {score:<5}   Kills: {kills:<3}   Revives: {revives}",
                 168, 240 + (rank - 1) * 30,
                 color=Color(255, 228, 110) if rank == 1 else Color('white'), size=14)

        self.retry_btn = RoundedRectangle(screen, 225, 476, 230, 58,
                                          Color(42, 185, 135), border=Color('white'), radius=12)
        Text(screen, 'PLAY AGAIN  [ENTER]', 258, 496, color=Color('white'), size=15, bold=True)
        self.lobby_btn = RoundedRectangle(screen, 505, 476, 230, 58,
                                          Color(46, 92, 168), border=Color('white'), radius=12)
        Text(screen, 'CHANGE CLASS  [L]', 540, 496, color=Color('white'), size=15, bold=True)

    def update(self, dt: float) -> None:
        if not self.net.connected():
            return
        phase = self.net.state.get('phase')
        if phase == 'playing':
            self.goto(ArenaScene(self.session))
        elif phase == 'lobby':
            self.goto(LobbyScene(self.session))

    def mousedown(self, location: Location, button: int) -> None:
        if button != 1 or not self.net.connected():
            return
        if self.retry_btn.contains(location):
            self.net.call('start_match')
        elif self.lobby_btn.contains(location):
            self.net.call('return_to_lobby')

    def keydown(self, key) -> None:
        name = str(key)
        if name == 'escape':
            self.net.close()
            self.screen().exit()
        elif name in ('return', 'enter', 'space') and self.net.connected():
            self.net.call('start_match')
        elif name == 'l' and self.net.connected():
            self.net.call('return_to_lobby')

    def networkevent(self, name: str, data: dict, sender) -> None:
        if name == 'clear_beacons':
            self.session.beacons.clear()
        elif name == 'beacon':
            self.session.record_beacon(data)

    def disconnected(self, reason: str) -> None:
        self.session.disconnect_reason = reason


# ============================================================================
# 6. LAUNCH
# ============================================================================

def main() -> None:
    host = sys.argv[1] if len(sys.argv) > 1 else 'localhost'
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 5005

    screen = Screen(WIDTH, HEIGHT, 'Starforge: Citadel Defense')
    net = Network(screen, host, port=port, room=StarforgeRoom,
                  game='starforge', precision={'angle': 1})

    # Smooth remote pilots' Location positions AND shortest-path headings.
    net.smooth('pos')
    net.smooth_angle('angle')

    screen.title(f'Starforge: Citadel Defense -- Player {net.id}')
    session = ClientSession(net, host)
    phase = net.state.get('phase', 'lobby')
    if phase == 'playing':
        screen.scene(ArenaScene(session))
    elif phase in ('victory', 'defeat'):
        screen.scene(SummaryScene(session))
    else:
        screen.scene(LobbyScene(session))

    # Screen.on_close() automatically shuts down `net` and any hosted Room!
    screen.loop(60)


if __name__ == '__main__':
    main()
