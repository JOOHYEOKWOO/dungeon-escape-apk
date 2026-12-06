import random
from collections import deque

import pygame


GOBLIN_HP = 2
GOBLIN_SPEED = 165
ORC_HP = 5
ORC_SPEED = 80
ORC_CONTACT_DAMAGE = 2
SKELETON_MAGE_HP = 10
SKELETON_MAGE_SPEED = 45
SKELETON_ARCHER_HP = 3
SKELETON_ARCHER_SPEED = 82
MAGE_ATTACK_COOLDOWN = 2.0
MAGE_TELEGRAPH_DURATION = 1.0
MAGE_ATTACK_RADIUS = 48
MAGE_AREA_DAMAGE = 1
ARCHER_ATTACK_COOLDOWN = 1.8
ARCHER_PROJECTILE_SPEED = 190
ARCHER_SIGHT_RANGE = 260
ARCHER_MIN_RANGE = 100
ARCHER_MAX_RANGE = 190
CHARGER_WINDUP_DURATION = 0.7
CHARGER_SPEED = 260
CHARGER_DISTANCE = 210
CHARGER_RECOVERY_DURATION = 0.9
PLAYER_BASE_SPEED = 190
MELEE_AGGRO_RANGE = 180
MELEE_LEASH_RANGE = 270
MELEE_CHASE_SPEED_RATIO = 0.88
PATROL_RADIUS = 54
STATE_IDLE = "idle"
STATE_PATROL = "patrol"
STATE_CHASE = "chase"
STATE_ATTACK = "attack"
STATE_RETURN = "return"
STATE_APPROACH = "approach"
STATE_RETREAT = "retreat"
STATE_WINDUP = "windup"
STATE_CHARGE = "charge"
STATE_RECOVERY = "recovery"
PIXEL_SIZE = 3


class Monster:
    sprite = ()
    palette = {}

    def __init__(self, spawn_rect, hp, speed, contact_damage=1, size=24, patrol_speed=None,
                 world_scale=1.0):
        self.spawn_center = tuple(spawn_rect.center)
        self.world_scale = max(0.1, world_scale)
        size = max(8, round(size * self.world_scale))
        self.rect = pygame.Rect(0, 0, size, size)
        self.rect.center = self.spawn_center
        self.position = pygame.Vector2(self.spawn_center)
        self.max_hp = hp
        self.hp = hp
        self.speed = speed * self.world_scale
        self.patrol_speed = (
            patrol_speed * self.world_scale if patrol_speed is not None else self.speed * 0.45
        )
        self.contact_damage = contact_damage
        self.state = STATE_IDLE
        self._state_timer = 0.4
        self._patrol_target = None
        self._random = random.Random(self.spawn_center[0] * 1009 + self.spawn_center[1])
        self._path = []
        self._path_target_cell = None
        self._path_refresh = 0.0
        self._path_goal_cell = None
        self._route_check_remaining = 0.0
        self._route_start_cell = None
        self._route_target_cell = None
        self._route_available = False
        self._sprite_surface = None
        self._sprite_block = None

    @property
    def alive(self):
        return self.hp > 0

    def take_damage(self, amount):
        self.hp = max(0, self.hp - amount)

    @staticmethod
    def _grid_for(walls):
        if not walls:
            return None
        tile = min(min(wall.width, wall.height) for wall in walls)
        origin_x = min(wall.left for wall in walls)
        origin_y = min(wall.top for wall in walls)
        right = max(wall.right for wall in walls)
        bottom = max(wall.bottom for wall in walls)
        columns = max(1, round((right - origin_x) / tile))
        rows = max(1, round((bottom - origin_y) / tile))
        blocked = set()
        for wall in walls:
            column = round((wall.left - origin_x) / tile)
            row = round((wall.top - origin_y) / tile)
            blocked.add((column, row))
        return tile, origin_x, origin_y, columns, rows, blocked

    @staticmethod
    def _cell_for(point, grid):
        tile, origin_x, origin_y, columns, rows, _ = grid
        column = int((point[0] - origin_x) // tile)
        row = int((point[1] - origin_y) // tile)
        return max(0, min(columns - 1, column)), max(0, min(rows - 1, row))

    @staticmethod
    def _cell_center(cell, grid):
        tile, origin_x, origin_y, _, _, _ = grid
        column, row = cell
        return pygame.Vector2(origin_x + (column + 0.5) * tile,
                              origin_y + (row + 0.5) * tile)

    @staticmethod
    def _cell_is_clear(cell, grid, walls, size):
        center = Monster._cell_center(cell, grid)
        body = pygame.Rect(0, 0, size, size)
        body.center = (round(center.x), round(center.y))
        return not any(body.colliderect(wall) for wall in walls)

    @staticmethod
    def _nearest_clear_cell(cell, grid, walls, size):
        _, _, _, columns, rows, _ = grid
        cell_column = max(0, min(columns - 1, cell[0]))
        cell_row = max(0, min(rows - 1, cell[1]))
        for distance in range(columns + rows - 1):
            first_row = max(0, cell_row - distance)
            last_row = min(rows - 1, cell_row + distance)
            for row in range(first_row, last_row + 1):
                column_offset = distance - abs(row - cell_row)
                columns_to_check = (
                    (cell_column,)
                    if column_offset == 0
                    else (cell_column - column_offset, cell_column + column_offset)
                )
                for column in columns_to_check:
                    if 0 <= column < columns:
                        candidate = (column, row)
                        if Monster._cell_is_clear(candidate, grid, walls, size):
                            return candidate
        return None, None

    @staticmethod
    def _find_path(start, goal, grid, walls=None, size=1):
        _, _, _, columns, rows, blocked = grid
        walls = walls if walls is not None else []
        if walls:
            start = Monster._nearest_clear_cell(start, grid, walls, size)
            goal = Monster._nearest_clear_cell(goal, grid, walls, size)
        if start is None or goal is None or start in blocked or goal in blocked:
            return []
        queue = deque([start])
        previous = {start: None}
        while queue:
            current = queue.popleft()
            if current == goal:
                break
            column, row = current
            for next_cell in ((column + 1, row), (column - 1, row),
                              (column, row + 1), (column, row - 1)):
                x, y = next_cell
                if (x < 0 or y < 0 or x >= columns or y >= rows
                        or next_cell in blocked or next_cell in previous):
                    continue
                if walls and not Monster._cell_is_clear(next_cell, grid, walls, size):
                    continue
                previous[next_cell] = current
                queue.append(next_cell)
        if goal not in previous:
            return []
        path = []
        cell = goal
        while cell != start:
            path.append(cell)
            cell = previous[cell]
        path.reverse()
        return [Monster._cell_center(cell, grid) for cell in path]

    def _has_route_to(self, target, walls):
        grid = self._grid_for(walls)
        if grid is None:
            return True
        start = self._cell_for(self.position, grid)
        goal = self._cell_for(target, grid)
        if walls:
            start = self._nearest_clear_cell(start, grid, walls, self.rect.width)
            goal = self._nearest_clear_cell(goal, grid, walls, self.rect.width)
        return start is not None and goal is not None and (
            start == goal or bool(self._find_path(start, goal, grid, walls, self.rect.width))
        )

    def _route_available_to(self, target, walls, delta_time):
        grid = self._grid_for(walls)
        if grid is None:
            return True
        start_cell = self._cell_for(self.position, grid)
        target_cell = self._cell_for(target, grid)
        self._route_check_remaining = max(0.0, self._route_check_remaining - delta_time)
        if (start_cell != self._route_start_cell or target_cell != self._route_target_cell
                or self._route_check_remaining <= 0):
            self._route_available = self._has_route_to(target, walls)
            self._route_start_cell = start_cell
            self._route_target_cell = target_cell
            self._route_check_remaining = 0.25
        return self._route_available

    @staticmethod
    def _has_line_of_sight(start, end, walls):
        start = (round(start[0]), round(start[1]))
        end = (round(end[0]), round(end[1]))
        return not any(wall.clipline(start, end) for wall in walls)

    def _move_vector(self, direction, delta_time, walls, bounds, other_monsters=(), speed=None):
        if direction.length_squared() == 0 or delta_time <= 0:
            return 0.0
        move_speed = self.speed if speed is None else speed
        delta = pygame.Vector2(direction)
        distance = delta.length()
        travel = min(distance, max(0.0, move_speed * delta_time))
        if distance <= 1e-6 or travel <= 0:
            return 0.0
        delta *= travel / distance
        steps = max(1, int(max(abs(delta.x), abs(delta.y)) + 0.999))
        step_x, step_y = delta.x / steps, delta.y / steps
        start = self.position.copy()

        for axis, step in ((0, step_x), (1, step_y)):
            if step == 0:
                continue
            for _ in range(steps):
                previous = self.position[axis]
                self.position[axis] += step
                minimum = (bounds.left + self.rect.width / 2 if axis == 0
                           else bounds.top + self.rect.height / 2)
                maximum = (bounds.right - self.rect.width / 2 if axis == 0
                           else bounds.bottom - self.rect.height / 2)
                self.position[axis] = max(minimum, min(maximum, self.position[axis]))
                self.rect.center = (round(self.position.x), round(self.position.y))
                blocked = any(self.rect.colliderect(wall) for wall in walls)
                blocked = blocked or any(
                    self.rect.colliderect(obstacle)
                    if isinstance(obstacle, pygame.Rect)
                    else obstacle is not self
                    and obstacle.alive
                    and self.rect.colliderect(obstacle.rect)
                    for obstacle in other_monsters
                )
                if blocked:
                    self.position[axis] = previous
                    self.rect.center = (round(self.position.x), round(self.position.y))

        return self.position.distance_to(start)

    def move_toward_point(self, target, delta_time, walls, bounds, other_monsters=(), speed=None):
        target = pygame.Vector2(target)
        grid = self._grid_for(walls)
        if grid is None:
            self._move_vector(target - self.position, delta_time, walls, bounds, other_monsters, speed)
            return self.position.distance_to(target) <= 3 * self.world_scale

        target_cell = self._cell_for(target, grid)
        start_cell = self._cell_for(self.position, grid)
        if walls:
            start_cell = self._nearest_clear_cell(start_cell, grid, walls, self.rect.width)
            goal_cell = self._nearest_clear_cell(target_cell, grid, walls, self.rect.width)
        else:
            goal_cell = target_cell
        if start_cell is None or goal_cell is None:
            return False

        if start_cell == goal_cell:
            self._path = []
            self._path_target_cell = target_cell
            waypoint = target
        else:
            self._path_refresh = max(0.0, self._path_refresh - delta_time)
            if (target_cell != self._path_target_cell
                    or goal_cell != self._path_goal_cell or self._path_refresh <= 0):
                self._path = self._find_path(start_cell, goal_cell, grid, walls, self.rect.width)
                self._path_target_cell = target_cell
                self._path_goal_cell = goal_cell
                self._path_refresh = 0.2
            if not self._path:
                return False
            waypoint = self._path[0]
            if self.position.distance_to(waypoint) <= 2 * self.world_scale:
                self._path.pop(0)
                waypoint = self._path[0] if self._path else self._cell_center(goal_cell, grid)

        self._move_vector(waypoint - self.position, delta_time, walls, bounds, other_monsters, speed)
        return self.position.distance_to(waypoint) <= 3 * self.world_scale

    def move_toward(self, target_rect, delta_time, walls, bounds, other_monsters=()):
        return self.move_toward_point(
            target_rect.center, delta_time, walls, bounds, other_monsters
        )

    def _choose_patrol_target(self, walls, bounds):
        origin = pygame.Vector2(self.spawn_center)
        for _ in range(12):
            angle = self._random.uniform(0, 360)
            distance = self._random.uniform(
                PATROL_RADIUS * 0.35 * self.world_scale,
                PATROL_RADIUS * self.world_scale,
            )
            candidate = origin + pygame.Vector2(distance, 0).rotate(angle)
            candidate.x = max(bounds.left + self.rect.width / 2,
                              min(bounds.right - self.rect.width / 2, candidate.x))
            candidate.y = max(bounds.top + self.rect.height / 2,
                              min(bounds.bottom - self.rect.height / 2, candidate.y))
            if self._has_route_to(candidate, walls):
                return candidate
        return origin

    def _patrol(self, delta_time, walls, bounds, other_monsters=()):
        if self.state == STATE_IDLE:
            self._state_timer -= delta_time
            if self._state_timer > 0:
                return
            self.state = STATE_PATROL
            self._patrol_target = self._choose_patrol_target(walls, bounds)
        if self._patrol_target is None:
            self._patrol_target = self._choose_patrol_target(walls, bounds)
        self.move_toward_point(
            self._patrol_target,
            delta_time,
            walls,
            bounds,
            other_monsters,
            self.patrol_speed,
        )
        if self.position.distance_to(self._patrol_target) <= 4 * self.world_scale:
            self.state = STATE_IDLE
            self._state_timer = self._random.uniform(0.35, 0.8)
            self._patrol_target = None

    def update(self, delta_time, target_rect, walls, bounds, player_speed=PLAYER_BASE_SPEED,
               other_monsters=()):
        if not self.alive:
            return False
        target = pygame.Vector2(target_rect.center)
        distance = self.position.distance_to(target)
        route_available = (
            self._route_available_to(target, walls, delta_time)
            if distance <= MELEE_AGGRO_RANGE * self.world_scale or self.state in (STATE_CHASE, STATE_ATTACK)
            else False
        )

        if self.state in (STATE_CHASE, STATE_ATTACK):
            if distance > MELEE_LEASH_RANGE * self.world_scale or not route_available:
                self.state = STATE_RETURN
                self._path = []
        elif self.state in (STATE_IDLE, STATE_PATROL):
            if distance <= MELEE_AGGRO_RANGE * self.world_scale and route_available:
                self.state = STATE_CHASE
                self._path = []

        if self.state in (STATE_CHASE, STATE_ATTACK):
            self.state = STATE_ATTACK if self.rect.colliderect(target_rect) else STATE_CHASE
            self.move_toward_point(
                target,
                delta_time,
                walls,
                bounds,
                other_monsters,
                min(self.speed, player_speed * MELEE_CHASE_SPEED_RATIO),
            )
        elif self.state == STATE_RETURN:
            self.move_toward_point(
                self.spawn_center, delta_time, walls, bounds, other_monsters, self.speed
            )
            if self.position.distance_to(self.spawn_center) <= 5 * self.world_scale:
                self.state = STATE_IDLE
                self._state_timer = 0.3
                self._patrol_target = None
        else:
            self._patrol(delta_time, walls, bounds, other_monsters)
        return False

    def draw(self, screen):
        if not self.alive:
            return
        rows = self.sprite
        sprite_width = max(map(len, rows))
        block = min(PIXEL_SIZE, max(1, self.rect.width // sprite_width))
        left = self.rect.centerx - sprite_width * block // 2
        top = self.rect.centery - len(rows) * block // 2
        shadow = pygame.Rect(
            0, 0, self.rect.width + round(6 * self.world_scale),
            max(2, round(8 * self.world_scale)),
        )
        shadow.midtop = (self.rect.centerx, self.rect.bottom - 2)
        pygame.draw.ellipse(screen, (32, 27, 35), shadow)
        outline = self.rect.inflate(round(4 * self.world_scale), round(4 * self.world_scale))
        outline_width = max(1, round(2 * self.world_scale))
        pygame.draw.rect(
            screen,
            (25, 23, 31),
            outline,
            outline_width,
            border_radius=max(1, round(5 * self.world_scale)),
        )
        if self._sprite_surface is None or self._sprite_block != block:
            sprite_surface = pygame.Surface(
                (sprite_width * block, len(rows) * block),
                pygame.SRCALPHA,
            )
            for row_index, row in enumerate(rows):
                for column, pixel in enumerate(row):
                    color = self.palette.get(pixel)
                    if color is not None:
                        pygame.draw.rect(
                            sprite_surface,
                            color,
                            (column * block, row_index * block, block, block),
                        )
            self._sprite_surface = sprite_surface
            self._sprite_block = block
        screen.blit(self._sprite_surface, (left, top))
        bar_height = max(1, round(3 * self.world_scale))
        bar = pygame.Rect(
            self.rect.left,
            self.rect.top - round(6 * self.world_scale),
            self.rect.width,
            bar_height,
        )
        pygame.draw.rect(screen, (65, 30, 30), bar)
        bar.width = round(bar.width * self.hp / self.max_hp)
        pygame.draw.rect(screen, (220, 70, 70), bar)

    def drain_projectiles(self):
        return []

    def reset(self):
        self.hp = self.max_hp
        self.position.update(self.spawn_center)
        self.rect.center = self.spawn_center
        self.state = STATE_IDLE
        self._state_timer = 0.4
        self._patrol_target = None
        self._path = []
        self._path_target_cell = None
        self._path_refresh = 0.0
        self._path_goal_cell = None
        self._route_check_remaining = 0.0
        self._route_start_cell = None
        self._route_target_cell = None
        self._route_available = False


class Goblin(Monster):
    sprite = (
        "...gggg...", "..gggggg..", ".gssssssg.", ".sseesss.",
        "..gggggg..", "..gggggg..", ".gggggggg.", ".ggbggbgg.", "..bb..bb..",
    )
    palette = {"g": (47, 130, 64), "s": (203, 151, 105), "e": (255, 236, 119), "b": (66, 47, 38)}

    def __init__(self, spawn_rect, world_scale=1.0):
        super().__init__(spawn_rect, GOBLIN_HP, GOBLIN_SPEED, 1, 24, 54, world_scale)


class Charger(Monster):
    sprite = (
        "...ooooo...", "..oooooooo.", ".oossssoo.", ".ssseesss.",
        ".ssssssss.", "..ssssssoo.", ".ooooooooo.", ".ooobboooo.",
        "..ooobooo..", "..bb...bb..",
    )
    palette = {"o": (120, 66, 43), "s": (184, 112, 78), "e": (255, 225, 125), "b": (51, 41, 38)}

    def __init__(self, spawn_rect, world_scale=1.0):
        super().__init__(
            spawn_rect, ORC_HP, ORC_SPEED, ORC_CONTACT_DAMAGE, 28, 38, world_scale
        )
        self._charge_direction = pygame.Vector2(1, 0)
        self._charge_remaining = 0.0

    @property
    def telegraphing(self):
        return self.alive and self.state == STATE_WINDUP

    def update(self, delta_time, target_rect, walls, bounds, player_speed=PLAYER_BASE_SPEED,
               other_monsters=()):
        if not self.alive:
            return False
        target = pygame.Vector2(target_rect.center)
        distance = self.position.distance_to(target)

        if self.state in (STATE_IDLE, STATE_PATROL):
            if (distance <= MELEE_AGGRO_RANGE * self.world_scale
                    and self._has_line_of_sight(self.position, target, walls)
                    and self._route_available_to(target, walls, delta_time)):
                self.state = STATE_WINDUP
                self._state_timer = CHARGER_WINDUP_DURATION
                self._charge_direction = target - self.position
                if self._charge_direction.length_squared():
                    self._charge_direction.normalize_ip()
            else:
                self._patrol(delta_time, walls, bounds, other_monsters)
        elif self.state == STATE_WINDUP:
            if distance > MELEE_LEASH_RANGE * self.world_scale or not self._has_line_of_sight(
                    self.position, target, walls):
                self.state = STATE_IDLE
                self._state_timer = 0.3
            else:
                self._charge_direction = target - self.position
                if self._charge_direction.length_squared():
                    self._charge_direction.normalize_ip()
                self._state_timer -= delta_time
                if self._state_timer <= 0:
                    self.state = STATE_CHARGE
                    self._charge_remaining = min(
                        CHARGER_DISTANCE * self.world_scale,
                        max(90 * self.world_scale, distance + 36 * self.world_scale),
                    )
        elif self.state == STATE_CHARGE:
            travelled = self._move_vector(
                self._charge_direction * self._charge_remaining,
                delta_time,
                walls,
                bounds,
                other_monsters,
                min(CHARGER_SPEED * self.world_scale, player_speed * 1.4),
            )
            self._charge_remaining -= travelled
            if travelled <= 0.1 or self._charge_remaining <= 0:
                self.state = STATE_RECOVERY
                self._state_timer = CHARGER_RECOVERY_DURATION
        elif self.state == STATE_RECOVERY:
            self._state_timer -= delta_time
            if self._state_timer <= 0:
                self.state = STATE_IDLE
                self._state_timer = 0.25
        return False

    def draw_telegraph(self, screen, offset=(0, 0)):
        if not self.telegraphing:
            return
        start = pygame.Vector2(self.rect.center) + pygame.Vector2(offset)
        end = start + self._charge_direction * 96 * self.world_scale
        pygame.draw.circle(
            screen, (255, 174, 76), start, max(2, round(15 * self.world_scale)),
            max(1, round(2 * self.world_scale)),
        )
        pygame.draw.line(screen, (255, 89, 58), start, end, max(1, round(4 * self.world_scale)))
        pygame.draw.circle(screen, (255, 224, 152), end, max(2, round(5 * self.world_scale)))

    def reset(self):
        super().reset()
        self._charge_direction.update(1, 0)
        self._charge_remaining = 0.0


class Orc(Charger):
    pass


class EnemyProjectile:
    def __init__(self, position, direction, speed=ARCHER_PROJECTILE_SPEED, damage=1,
                 world_scale=1.0):
        self.position = pygame.Vector2(position)
        self.direction = pygame.Vector2(direction)
        if self.direction.length_squared() == 0:
            self.direction.update(1, 0)
        else:
            self.direction.normalize_ip()
        self.world_scale = max(0.1, world_scale)
        self.speed = speed * self.world_scale
        self.damage = damage
        size = max(4, round(8 * self.world_scale))
        self.rect = pygame.Rect(0, 0, size, size)
        self.rect.center = self.position
        self.active = True

    def update(self, delta_time, walls, bounds):
        if not self.active:
            return
        delta = self.direction * self.speed * delta_time
        steps = max(1, int(max(abs(delta.x), abs(delta.y)) + 0.999))
        step = delta / steps
        for _ in range(steps):
            self.position += step
            self.rect.center = (round(self.position.x), round(self.position.y))
            if (not bounds.contains(self.rect)
                    or any(self.rect.colliderect(wall) for wall in walls)):
                self.active = False
                return

    def collides_with(self, target_rect):
        return self.active and self.rect.colliderect(target_rect)

    def draw(self, screen, offset=(0, 0)):
        if self.active:
            center = (self.rect.centerx + offset[0], self.rect.centery + offset[1])
            pygame.draw.circle(screen, (255, 105, 68), center, max(2, round(6 * self.world_scale)))
            pygame.draw.circle(screen, (255, 222, 162), center, max(1, round(2 * self.world_scale)))


class SkeletonArcher(Monster):
    sprite = (
        "...ssss...", "..swwwwws..", ".swwssswws.", ".ssseessss.",
        "..ssssss..", ".pppppppp.", "..pp..pp..", ".bb....bb.",
    )
    palette = {"s": (183, 177, 164), "w": (79, 56, 49), "e": (255, 222, 137),
               "p": (105, 72, 131), "b": (55, 43, 38)}

    def __init__(self, spawn_rect, world_scale=1.0):
        super().__init__(
            spawn_rect, SKELETON_ARCHER_HP, SKELETON_ARCHER_SPEED, 1, 26, 42, world_scale
        )
        self.attack_cooldown = 0.65
        self.projectiles = []
        self._strafe_target = None
        self._strafe_timer = 0.0
        self._strafe_side = 1

    def update(self, delta_time, target_rect, walls, bounds, player_speed=PLAYER_BASE_SPEED,
               other_monsters=()):
        if not self.alive:
            return False
        target = pygame.Vector2(target_rect.center)
        distance = self.position.distance_to(target)
        visible = self._has_line_of_sight(self.position, target, walls)
        movement_speed = min(self.speed, player_speed * 0.55)

        if distance > ARCHER_SIGHT_RANGE * self.world_scale:
            if self.state in (STATE_APPROACH, STATE_RETREAT, STATE_ATTACK):
                self.state = STATE_RETURN
                self._path = []
            if self.state == STATE_RETURN:
                self.move_toward_point(
                    self.spawn_center, delta_time, walls, bounds, other_monsters, self.speed
                )
                if self.position.distance_to(self.spawn_center) <= 5 * self.world_scale:
                    self.state = STATE_IDLE
                    self._state_timer = 0.3
            else:
                self._patrol(delta_time, walls, bounds, other_monsters)
            return False

        self.attack_cooldown = max(0.0, self.attack_cooldown - delta_time)
        if not self._route_available_to(target, walls, delta_time):
            self.state = STATE_PATROL
            self._patrol(delta_time, walls, bounds, other_monsters)
            return False

        if not visible or distance > ARCHER_MAX_RANGE * self.world_scale:
            self.state = STATE_APPROACH
            self._strafe_target = None
            self.move_toward_point(
                target, delta_time, walls, bounds, other_monsters, movement_speed
            )
        elif distance < ARCHER_MIN_RANGE * self.world_scale:
            self.state = STATE_RETREAT
            self._strafe_target = None
            away = self.position - target
            if away.length_squared() == 0:
                away.update(1, 0)
            destination = self.position + away.normalize() * ARCHER_MIN_RANGE * self.world_scale
            self.move_toward_point(
                destination, delta_time, walls, bounds, other_monsters, movement_speed
            )
        else:
            self.state = STATE_ATTACK
            self._strafe_timer -= delta_time
            if self._strafe_target is None or self._strafe_timer <= 0 \
                    or self.position.distance_to(self._strafe_target) <= 5 * self.world_scale:
                self._strafe_side *= -1
                perpendicular = (target - self.position).rotate(90 * self._strafe_side)
                if perpendicular.length_squared():
                    perpendicular.scale_to_length(44 * self.world_scale)
                self._strafe_target = self.position + perpendicular
                self._strafe_timer = 1.0
            self.move_toward_point(
                self._strafe_target, delta_time, walls, bounds, other_monsters,
                movement_speed * 0.65
            )
            if self.attack_cooldown <= 0:
                self.projectiles.append(
                    EnemyProjectile(
                        self.rect.center,
                        target - self.position,
                        world_scale=self.world_scale,
                    )
                )
                self.attack_cooldown = ARCHER_ATTACK_COOLDOWN
        return False

    def drain_projectiles(self):
        projectiles = self.projectiles
        self.projectiles = []
        return projectiles

    def reset(self):
        super().reset()
        self.attack_cooldown = 0.65
        self.projectiles.clear()
        self._strafe_target = None
        self._strafe_timer = 0.0
        self._strafe_side = 1


class MageAttackZone:
    def __init__(self, center, world_scale=1.0):
        self.center = pygame.Vector2(center)
        self.remaining = MAGE_TELEGRAPH_DURATION
        self.radius = max(6, round(MAGE_ATTACK_RADIUS * world_scale))
        diameter = self.radius * 2 + 4
        self._marker = pygame.Surface((diameter, diameter), pygame.SRCALPHA)

    def update(self, delta_time):
        self.remaining = max(0.0, self.remaining - delta_time)
        return self.remaining <= 0.0

    def hits(self, target_rect):
        closest_x = max(target_rect.left, min(self.center.x, target_rect.right))
        closest_y = max(target_rect.top, min(self.center.y, target_rect.bottom))
        dx, dy = self.center.x - closest_x, self.center.y - closest_y
        return dx * dx + dy * dy <= self.radius * self.radius

    def draw(self, screen, offset=(0, 0)):
        progress = 1.0 - self.remaining / MAGE_TELEGRAPH_DURATION
        alpha = round(45 + 190 * progress)
        red = 150 + round(105 * progress)
        diameter = self.radius * 2 + 4
        marker = self._marker
        marker.fill((0, 0, 0, 0))
        center = diameter // 2
        pygame.draw.circle(marker, (red, 20, 28, alpha), (center, center), self.radius)
        pygame.draw.circle(marker, (255, 35, 40, min(255, alpha + 15)),
                           (center, center), self.radius, max(2, round(2 + progress * 3)))
        screen.blit(marker, (round(self.center.x - center + offset[0]),
                             round(self.center.y - center + offset[1])))


class SkeletonMage(Monster):
    sprite = (
        "....wwwww....", "...wwwwwww...", "..wwsssssww..", "..wsssssssw..",
        "..wssseessw..", "..wsssssssw..", "...wwwww...", "..ppppppppp..",
        ".ppppppppppp.", ".ppp..ppp..pp.", "..pp..pp..pp..",
    )
    palette = {"w": (224, 218, 198), "s": (183, 177, 164), "e": (118, 231, 255), "p": (104, 60, 154)}

    def __init__(self, spawn_rect, world_scale=1.0):
        super().__init__(
            spawn_rect, SKELETON_MAGE_HP, SKELETON_MAGE_SPEED, 1, 42,
            world_scale=world_scale,
        )
        self.attack_cooldown = MAGE_ATTACK_COOLDOWN
        self.attack_zones = []
        self._random = random.Random()

    @property
    def telegraphing(self):
        return bool(self.attack_zones)

    def _start_volley(self, target_rect, bounds):
        inset = round((MAGE_ATTACK_RADIUS + 4) * self.world_scale)
        safe_left, safe_right = bounds.left + inset, bounds.right - inset
        safe_top, safe_bottom = bounds.top + inset, bounds.bottom - inset
        player_center = pygame.Vector2(target_rect.center)
        player_center.x = max(safe_left, min(safe_right, player_center.x))
        player_center.y = max(safe_top, min(safe_bottom, player_center.y))
        centers = [player_center]
        for _ in range(2):
            centers.append((self._random.uniform(safe_left, safe_right),
                             self._random.uniform(safe_top, safe_bottom)))
        self.attack_zones = [
            MageAttackZone(center, self.world_scale) for center in centers
        ]

    def update(self, delta_time, target_rect, walls, bounds, player_speed=PLAYER_BASE_SPEED,
               other_monsters=()):
        if not self.alive:
            return False
        self.move_toward_point(
            target_rect.center,
            delta_time,
            walls,
            bounds,
            other_monsters,
            min(self.speed, player_speed * 0.3),
        )
        if not self.attack_zones:
            self.attack_cooldown -= delta_time
            if self.attack_cooldown <= 0:
                self._start_volley(target_rect, bounds)
            return False
        hit_player = False
        unresolved = []
        for zone in self.attack_zones:
            if zone.update(delta_time):
                hit_player = hit_player or zone.hits(target_rect)
            else:
                unresolved.append(zone)
        self.attack_zones = unresolved
        if not self.attack_zones:
            self.attack_cooldown = MAGE_ATTACK_COOLDOWN
        return hit_player

    def draw_telegraph(self, screen, offset=(0, 0)):
        for zone in self.attack_zones:
            zone.draw(screen, offset)

    def reset(self):
        super().reset()
        self.attack_cooldown = MAGE_ATTACK_COOLDOWN
        self.attack_zones = []


def create_monster(kind, spawn_rect, world_scale=1.0):
    constructors = {
        "goblin": Goblin,
        "orc": Orc,
        "charger": Charger,
        "skeleton_archer": SkeletonArcher,
        "skeleton_mage": SkeletonMage,
    }
    if kind not in constructors:
        raise ValueError(f"Unknown monster kind: {kind}")
    return constructors[kind](spawn_rect, world_scale)
