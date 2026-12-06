import math
import random
import pygame

import combat
import dungeon_map
import monsters as monster_types
import touch_controls

SCREEN_WIDTH = 800
SCREEN_HEIGHT = 700
FPS = 60
TITLE_POSITION = (36, 4)
HUD_STATUS_Y = 55
MESSAGE_CONTROL_GAP = 6
MESSAGE_DURATION = 1.5
PLAYER_SPEED = 190
PLAYER_SIZE = 26
PLAYER_COLLISION_INSET = 2
MAX_HP = combat.MAX_HP
BACKGROUND = (13, 15, 20)
FLOOR = (34, 36, 42)
FLOOR_LINE = (43, 45, 51)
WALL = (83, 75, 68)
WALL_EDGE = (130, 111, 87)
TEXT = (225, 219, 202)
MUTED_TEXT = (157, 157, 157)
HEART_COLOR = (224, 92, 92)
HEART_EMPTY = (92, 68, 68)
SUCCESS_TEXT = (255, 224, 161)
LASER_COLOR = (92, 210, 255)
KEY_COLOR = (255, 210, 74)
SPEED_COLOR = (82, 220, 190)
SHIELD_COLOR = (122, 154, 255)
LASER_SPEED = 520
LASER_COOLDOWN = 0.55
SPEED_DURATION = 8.0
SHIELD_DURATION = 8.0
ATTACK_ANIMATION_DURATION = 0.25
ATTACK_HITSTOP_DURATION = 0.045
SWORD_TRAIL_DURATION = 0.2
SWORD_TRAIL_SIZE = 96
_effect_timer_font = None


def start_message(text):
    return text, MESSAGE_DURATION


def advance_message(message, remaining, delta_time):
    remaining = max(0.0, remaining - delta_time)
    if remaining <= 1e-6:
        return "", 0.0
    return message, remaining


class LaserProjectile:
    def __init__(self, position, direction):
        self.direction = pygame.Vector2(direction)
        if self.direction.length_squared() == 0:
            self.direction.update(1, 0)
        else:
            self.direction.normalize_ip()
        self.rect = pygame.Rect(round(position.x - 4), round(position.y - 4), 8, 8)
        self.active = True

    def update(self, delta_time, walls):
        if not self.active:
            return
        self.rect.x += round(self.direction.x * LASER_SPEED * delta_time)
        self.rect.y += round(self.direction.y * LASER_SPEED * delta_time)
        if any(self.rect.colliderect(wall) for wall in walls):
            self.active = False

    def collides_with(self, target_rect):
        return self.active and self.rect.colliderect(target_rect)

    def draw(self, screen):
        if self.active:
            pygame.draw.circle(screen, LASER_COLOR, self.rect.center, 7)
            pygame.draw.circle(screen, (210, 245, 255), self.rect.center, 3)


def create_synth_sound(kind):
    """Generate short game sounds at runtime, with no external audio files."""
    try:
        pygame.mixer.init(frequency=22050, size=-16, channels=1)
    except pygame.error:
        return None

    sample_rate = 22050
    duration = 0.16 if kind == "sword" else 0.11
    sample_count = int(sample_rate * duration)
    sound_buffer = bytearray()
    random.seed(kind)

    for index in range(sample_count):
        time = index / sample_rate
        decay = max(0.0, 1.0 - time / duration)
        if kind == "sword":
            frequency = 520 - time * 1700
            wave = math.sin(2 * math.pi * frequency * time)
            noise = random.uniform(-0.28, 0.28)
            value = int(2800 * decay * (0.72 * wave + 0.28 * noise))
        else:
            frequency = 950 - time * 5200
            wave = math.sin(2 * math.pi * max(180, frequency) * time)
            value = int(3600 * decay * (0.78 * wave + 0.22 * random.uniform(-1.0, 1.0)))
        value = max(-32767, min(32767, value))
        sound_buffer.extend(int(value).to_bytes(2, byteorder="little", signed=True))

    try:
        return pygame.mixer.Sound(buffer=bytes(sound_buffer))
    except (pygame.error, ValueError):
        return None


def draw_hearts(screen, small_font, hp=MAX_HP):
    width = screen.get_width()
    screen.blit(small_font.render("체력", True, TEXT), (width - 184, 13))
    for index in range(MAX_HP):
        x, y = width - 115 + index * 25, 30
        color = HEART_COLOR if index < hp else HEART_EMPTY
        pygame.draw.circle(screen, color, (x - 5, y), 7)
        pygame.draw.circle(screen, color, (x + 5, y), 7)
        pygame.draw.polygon(screen, color, ((x - 12, y + 2), (x + 12, y + 2), (x, y + 13)))
    screen.blit(
        small_font.render(f"{max(0, hp)}/{MAX_HP}", True, TEXT),
        (width - 42, 18),
    )


def draw_adventurer(screen, player_rect, facing_left=False, walking=False, animation_time=0.0,
                    attack_direction=None, attack_time_remaining=0.0):
    body_color = (119, 31, 42) if facing_left else (190, 43, 55)
    body = pygame.Rect(0, 0, 18, 24)
    body.center = player_rect.center
    pygame.draw.ellipse(
        screen,
        (34, 28, 29),
        (body.left - 3, body.bottom - 1, body.width + 6, 8),
    )
    pygame.draw.rect(screen, (47, 28, 34), body.inflate(4, 4), border_radius=5)
    pygame.draw.rect(screen, body_color, body)
    pygame.draw.line(
        screen,
        (226, 180, 122),
        (body.centerx, body.top + 9),
        (body.centerx, body.bottom - 4),
        2,
    )
    pygame.draw.circle(screen, (78, 43, 36), (body.centerx, body.top + 4), 6)
    pygame.draw.circle(screen, (239, 184, 135), (body.centerx, body.top + 4), 5)
    eye_x = body.centerx + (-2 if facing_left else 2)
    pygame.draw.circle(screen, (45, 37, 34), (eye_x, body.top + 4), 1)
    foot_y = body.bottom - 2
    foot_shift = 3 if walking and int(animation_time / 0.14) % 2 else 0
    pygame.draw.line(screen, (74, 48, 37), (body.left + 4, foot_y), (body.left + foot_shift, foot_y + 5), 3)
    pygame.draw.line(screen, (74, 48, 37), (body.right - 5, foot_y), (body.right - 4 - foot_shift, foot_y + 5), 3)
    if attack_direction is not None and attack_time_remaining > 0:
        direction = pygame.Vector2(attack_direction)
        if direction.length_squared() == 0:
            direction.update(1, 0)
        direction.normalize_ip()
        end = pygame.Vector2(player_rect.center) + direction * 31
        pygame.draw.line(screen, (230, 230, 240), player_rect.center, end, 4)
    else:
        facing = -1 if facing_left else 1
        pygame.draw.line(screen, (220, 229, 232), body.center, (body.centerx + facing * 15, body.centery), 3)


def draw_sword_energy(screen, player_rect, attack_direction, time_remaining):
    if time_remaining <= 0:
        return
    direction = pygame.Vector2(attack_direction)
    if direction.length_squared() == 0:
        direction.update(1, 0)
    direction.normalize_ip()
    alpha = max(0, min(255, round(255 * time_remaining / SWORD_TRAIL_DURATION)))
    effect = pygame.Surface((SWORD_TRAIL_SIZE, SWORD_TRAIL_SIZE), pygame.SRCALPHA)
    center = pygame.Vector2(SWORD_TRAIL_SIZE / 2, SWORD_TRAIL_SIZE / 2)
    points = [tuple(center + direction.rotate(angle) * radius) for angle, radius in
              [(-65, 34), (-35, 29), (0, 27), (35, 29), (65, 34), (45, 22), (0, 20), (-45, 22)]]
    pygame.draw.polygon(effect, (255, 174, 24, alpha), points)
    effect_rect = effect.get_rect(center=(player_rect.centerx + round(direction.x * 5),
                                          player_rect.centery + round(direction.y * 5)))
    screen.blit(effect, effect_rect)


def update_sprite_facing(facing_left, direction):
    if direction.x < 0:
        return True
    if direction.x > 0:
        return False
    return facing_left


def advance_attack_animation(delta_time, time_remaining, hitstop_remaining, hitstop_applied):
    if time_remaining <= 0:
        return 0.0, 0.0, hitstop_applied
    if hitstop_remaining > 0:
        return time_remaining, max(0.0, hitstop_remaining - delta_time), hitstop_applied
    next_time = max(0.0, time_remaining - delta_time)
    midpoint = ATTACK_ANIMATION_DURATION / 2
    if not hitstop_applied and time_remaining > midpoint >= next_time:
        return midpoint, ATTACK_HITSTOP_DURATION, True
    return next_time, 0.0, hitstop_applied


def get_movement_direction(keys):
    horizontal = int(keys[pygame.K_RIGHT] or keys[pygame.K_d]) - int(keys[pygame.K_LEFT] or keys[pygame.K_a])
    vertical = int(keys[pygame.K_DOWN] or keys[pygame.K_s]) - int(keys[pygame.K_UP] or keys[pygame.K_w])
    direction = pygame.Vector2(horizontal, vertical)
    if direction.length_squared() > 0:
        direction.normalize_ip()
    return direction


def clamp_player_position(position, bounds, size):
    position.x = max(bounds.left + size / 2, min(position.x, bounds.right - size / 2))
    position.y = max(bounds.top + size / 2, min(position.y, bounds.bottom - size / 2))


def move_player(player, player_position, direction, delta_time, floor_rect, walls,
                speed=PLAYER_SPEED, monsters=()):
    if direction.length_squared() == 0:
        return
    movement = direction * speed * delta_time
    steps = max(1, math.ceil(max(abs(movement.x), abs(movement.y))))
    step_x = movement.x / steps
    step_y = movement.y / steps
    collision_rect = player.inflate(-2 * PLAYER_COLLISION_INSET, -2 * PLAYER_COLLISION_INSET)

    for axis, step in ((0, step_x), (1, step_y)):
        if step == 0:
            continue
        for _ in range(steps):
            previous_position = player_position[axis]
            player_position[axis] += step
            clamp_player_position(player_position, floor_rect, player.width)
            player.center = (round(player_position.x), round(player_position.y))
            collision_rect.center = player.center
            blocked_by_wall = any(collision_rect.colliderect(wall) for wall in walls)
            blocked_by_monster = any(
                monster.alive and collision_rect.colliderect(monster.rect)
                for monster in monsters
            )
            if blocked_by_wall or blocked_by_monster:
                player_position[axis] = previous_position
                player.center = (round(player_position.x), round(player_position.y))
                collision_rect.center = player.center


def reset_game(player, player_position, start_rect):
    player.center = start_rect.center
    player_position.update(player.center)
    return False


def can_advance_from_exit(player_rect, exit_rect, stage_index, key_collected):
    return (
        exit_rect is not None
        and stage_index < dungeon_map.BOSS_STAGE_INDEX
        and key_collected
        and player_rect.colliderect(exit_rect)
    )


def format_clear_time(total_seconds):
    total_seconds = max(0, int(total_seconds))
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes:02d}:{seconds:02d}"


def draw_key(screen, rect):
    center = rect.center
    pygame.draw.circle(screen, KEY_COLOR, (center[0] - 5, center[1] - 4), 5)
    pygame.draw.line(screen, KEY_COLOR, (center[0], center[1] - 1), (center[0] + 9, center[1] + 8), 4)
    pygame.draw.line(screen, KEY_COLOR, (center[0] + 6, center[1] + 5), (center[0] + 9, center[1] + 2), 3)


def draw_item(screen, item_type, rect):
    cx, cy = rect.center
    if item_type == "H":
        pygame.draw.circle(screen, HEART_COLOR, (cx - 5, cy - 3), 6)
        pygame.draw.circle(screen, HEART_COLOR, (cx + 5, cy - 3), 6)
        pygame.draw.polygon(screen, HEART_COLOR, ((cx - 11, cy), (cx + 11, cy), (cx, cy + 13)))
    elif item_type == "P":
        pygame.draw.rect(screen, SPEED_COLOR, rect.inflate(-8, -8), border_radius=5)
        pygame.draw.polygon(screen, (235, 255, 245), ((cx - 5, cy - 8), (cx + 7, cy), (cx - 1, cy + 8), (cx - 1, cy + 2), (cx - 8, cy + 2)))
    elif item_type == "B":
        pygame.draw.rect(screen, SHIELD_COLOR, rect.inflate(-7, -7), border_radius=5)
        pygame.draw.polygon(screen, (210, 245, 255), ((cx, cy - 10), (cx + 8, cy - 6), (cx + 6, cy + 6), (cx, cy + 11), (cx - 6, cy + 6), (cx - 8, cy - 6)))
    elif item_type == "G":
        pygame.draw.rect(screen, (64, 78, 112), (cx - 10, cy - 5, 23, 10))
        pygame.draw.rect(screen, LASER_COLOR, (cx + 7, cy - 2, 9, 4))
        pygame.draw.rect(screen, (48, 58, 90), (cx - 3, cy + 4, 7, 10))


def draw_active_effects(screen, small_font, speed_remaining, shield_remaining):
    global _effect_timer_font
    effects = (("P", speed_remaining), ("B", shield_remaining))
    for index, (kind, remaining) in enumerate(effects):
        if remaining <= 0:
            continue
        rect = pygame.Rect(0, 0, 30, 30)
        rect.center = (515 + index * 55, 24)
        draw_item(screen, kind, rect)
        if _effect_timer_font is None:
            _effect_timer_font = touch_controls.load_ui_font(16)
        label = _effect_timer_font.render(f"{remaining:.1f}초", True, TEXT)
        screen.blit(label, label.get_rect(center=(rect.centerx, rect.bottom + 5)))


def draw_dungeon_gate(screen, rect):
    frame = rect.inflate(-3, -3)
    opening = frame.inflate(-6, -6)
    pygame.draw.rect(screen, (120, 98, 72), frame, border_radius=5)
    pygame.draw.rect(screen, (30, 30, 33), opening, border_radius=4)
    door = opening.inflate(-3, -2)
    pygame.draw.rect(screen, (91, 58, 39), door)
    pygame.draw.line(screen, (139, 91, 53), (door.left + door.width // 3, door.top), (door.left + door.width // 3, door.bottom), 2)
    pygame.draw.line(screen, (62, 43, 34), (door.left + 2 * door.width // 3, door.top), (door.left + 2 * door.width // 3, door.bottom), 2)
    pygame.draw.line(screen, (190, 170, 130), (door.left, door.centery), (door.right, door.centery), 2)
    pygame.draw.circle(screen, KEY_COLOR, (door.right - 4, door.centery), 2)
    pygame.draw.rect(screen, (205, 179, 126), frame, 2, border_radius=5)


def draw_reward_chest(screen, rect):
    pygame.draw.rect(screen, (94, 52, 31), rect, border_radius=3)
    pygame.draw.rect(screen, (194, 127, 54), rect, 3, border_radius=3)
    pygame.draw.rect(screen, (218, 172, 76), (rect.centerx - 4, rect.centery - 3, 8, 10))
    pygame.draw.circle(screen, (255, 226, 130), (rect.centerx, rect.centery + 1), 2)


def draw_cave_tile(screen, rect, tile, column, row):
    seed = (column * 92821 + row * 68917) & 0xFFFFFFFF
    if tile == "#":
        pygame.draw.rect(screen, (47, 42, 42), rect)
        inset = 2 + seed % 4
        points = ((rect.left + inset, rect.top + 4),
                  (rect.left + rect.width // 3, rect.top + inset),
                  (rect.right - 4, rect.top + 3 + seed % 5),
                  (rect.right - inset, rect.top + rect.height // 2),
                  (rect.right - 4, rect.bottom - 4),
                  (rect.left + rect.width // 2, rect.bottom - inset),
                  (rect.left + 3, rect.bottom - 3),
                  (rect.left + inset, rect.top + rect.height // 2))
        pygame.draw.polygon(screen, (78, 67, 59), points)
        pygame.draw.lines(screen, (119, 96, 73), True, points, 2)
        pygame.draw.line(screen, (48, 45, 43), (rect.left + 6, rect.top + rect.height // 2),
                         (rect.left + rect.width // 2, rect.top + 8), 2)
        pygame.draw.polygon(screen, (56, 76, 52),
                            ((rect.left + 4, rect.bottom - 5),
                             (rect.left + 12 + seed % 8, rect.bottom - 7),
                             (rect.left + 17, rect.bottom - 2)))
        for i in range(3):
            x = rect.left + 5 + (seed >> (i * 3) & 0xF) % max(1, rect.width - 10)
            y = rect.top + 5 + (seed >> (i * 5 + 2) & 0xF) % max(1, rect.height - 10)
            pygame.draw.circle(screen, (104, 85, 68), (x, y), 1 + (seed >> i & 1))
    else:
        pygame.draw.rect(screen, (31, 39, 38), rect)
        pygame.draw.rect(screen, (42, 51, 47), rect.inflate(-3, -3))
        pygame.draw.line(screen, (54, 63, 54), (rect.left + 5, rect.top + 9),
                         (rect.left + 12 + seed % 12, rect.top + 7 + seed % 5), 1)
        pygame.draw.line(screen, (26, 33, 33), (rect.left + 9, rect.bottom - 5),
                         (rect.left + 15 + seed % 10, rect.bottom - 13), 1)
        if seed % 7 == 0:
            pygame.draw.circle(screen, (52, 91, 72), (rect.centerx + (seed % 9) - 4, rect.centery), 2)
        if row > 0 and seed % 11 == 0:
            pygame.draw.polygon(screen, (73, 82, 68),
                                ((rect.centerx - 5, rect.top + 1),
                                 (rect.centerx + 5, rect.top + 1),
                                 (rect.centerx, rect.top + 9)))
    pygame.draw.rect(screen, (20, 25, 26), rect, 1)


def create_stage_tile_layer(floor_rect, stage_index):
    tile_layer = pygame.Surface(floor_rect.size, pygame.SRCALPHA)
    for row, line in enumerate(dungeon_map.get_stage_map(stage_index)):
        for column, tile in enumerate(line):
            rect = dungeon_map.tile_rect(column, row, floor_rect, stage_index)
            draw_cave_tile(
                tile_layer,
                rect.move(-floor_rect.left, -floor_rect.top),
                tile,
                column,
                row,
            )
    return tile_layer


def draw_cave_frame(screen, room_rect):
    pygame.draw.rect(screen, (12, 16, 18), room_rect, border_radius=12)
    pygame.draw.rect(screen, (67, 59, 49), room_rect, 3, border_radius=12)
    pygame.draw.rect(screen, (109, 87, 61), room_rect.inflate(-8, -8), 1, border_radius=9)
    for x, y in (
        (room_rect.left + 5, room_rect.top + 5),
        (room_rect.right - 6, room_rect.top + 5),
        (room_rect.left + 5, room_rect.bottom - 6),
        (room_rect.right - 6, room_rect.bottom - 6),
    ):
        pygame.draw.circle(screen, (29, 34, 33), (x, y), 5)
        pygame.draw.circle(screen, (116, 95, 67), (x, y), 2)


def draw_hud_chip(screen, font, text, rect, color=TEXT):
    pygame.draw.rect(screen, (28, 34, 34), rect, border_radius=8)
    pygame.draw.rect(screen, (72, 76, 65), rect, 1, border_radius=8)
    label = font.render(text, True, color)
    screen.blit(label, label.get_rect(midleft=(rect.left + 10, rect.centery)))


def draw_cave_banner(screen, title, subtitle, center):
    title_rect = title.get_rect(center=center)
    subtitle_rect = subtitle.get_rect(midtop=(center[0], title_rect.bottom + 5))
    panel_rect = title_rect.union(subtitle_rect).inflate(28, 18)
    pygame.draw.rect(screen, (17, 22, 22), panel_rect, border_radius=12)
    pygame.draw.rect(screen, (123, 99, 65), panel_rect, 2, border_radius=12)
    screen.blit(title, title_rect)
    screen.blit(subtitle, subtitle_rect)


def draw_dungeon(screen, title_font, small_font, room_rect, hp=MAX_HP, game_over=False,
                 stage_index=0, key_collected=False, laser_collected=False,
                 speed_remaining=0.0, shield_remaining=0.0, message="",
                 final_cleared=False, elapsed_time=0.0, exit_rect=None,
                 screen_shake_x=0, screen_shake_y=0, stage_tile_layers=None):
    screen.fill(BACKGROUND)
    pygame.draw.rect(screen, (18, 22, 23), (18, 5, screen.get_width() - 36, 82), border_radius=13)
    pygame.draw.rect(screen, (76, 69, 57), (18, 5, screen.get_width() - 36, 82), 2, border_radius=13)
    screen.blit(
        title_font.render("던전 탈출", True, TEXT),
        (TITLE_POSITION[0], TITLE_POSITION[1]),
    )
    draw_hearts(screen, small_font, hp)
    draw_hud_chip(
        screen,
        small_font,
        f"구역 {stage_index + 1} / {dungeon_map.get_stage_count()}",
        pygame.Rect(32, HUD_STATUS_Y, 151, 29),
    )
    if stage_index >= dungeon_map.BOSS_STAGE_INDEX:
        objective = "목표  마법사 처치"
        objective_color = SUCCESS_TEXT
    elif key_collected:
        objective = "목표  출구로 이동"
        objective_color = KEY_COLOR
    else:
        objective = "목표  열쇠 찾기"
        objective_color = TEXT
    draw_hud_chip(
        screen,
        small_font,
        objective,
        pygame.Rect(192, HUD_STATUS_Y, 235, 29),
        objective_color,
    )
    if stage_index < dungeon_map.BOSS_STAGE_INDEX:
        weapon = "장비  레이저" if laser_collected else "장비  검"
        weapon_color = LASER_COLOR if laser_collected else MUTED_TEXT
    else:
        weapon = "보스 전투"
        weapon_color = SUCCESS_TEXT
    draw_hud_chip(
        screen,
        small_font,
        weapon,
        pygame.Rect(436, HUD_STATUS_Y, 142, 29),
        weapon_color,
    )
    draw_hud_chip(
        screen,
        small_font,
        f"시간  {format_clear_time(elapsed_time)}",
        pygame.Rect(586, HUD_STATUS_Y, 180, 29),
    )
    draw_active_effects(screen, small_font, speed_remaining, shield_remaining)

    draw_cave_frame(screen, room_rect.move(screen_shake_x, screen_shake_y))
    floor_base = room_rect.inflate(-18, -18)
    floor = floor_base.move(screen_shake_x, screen_shake_y)
    pygame.draw.rect(screen, (21, 28, 29), floor)
    if stage_tile_layers is None:
        for row, line in enumerate(dungeon_map.get_stage_map(stage_index)):
            for column, tile in enumerate(line):
                rect = dungeon_map.tile_rect(column, row, floor, stage_index)
                draw_cave_tile(
                    screen,
                    rect.move(-screen_shake_x, -screen_shake_y),
                    tile,
                    column,
                    row,
                )
    else:
        layer_index = max(0, min(stage_index, len(stage_tile_layers) - 1))
        screen.blit(stage_tile_layers[layer_index], floor_base.topleft)
    if exit_rect is not None:
        draw_dungeon_gate(screen, exit_rect.move(screen_shake_x, screen_shake_y))

    controls = small_font.render(
        "이동 WASD / 방향키   공격 SPACE   재시작 R   종료 ESC",
        True,
        TEXT,
    )
    controls_rect = controls.get_rect(
        midbottom=(screen.get_width() // 2, screen.get_height() - 6)
    )
    pygame.draw.rect(
        screen,
        (18, 22, 23),
        controls_rect.inflate(22, 12),
        border_radius=9,
    )
    pygame.draw.rect(
        screen,
        (67, 59, 49),
        controls_rect.inflate(22, 12),
        1,
        border_radius=9,
    )
    screen.blit(controls, controls_rect)
    if final_cleared:
        title = title_font.render("모든 구역 정복!", True, SUCCESS_TEXT)
        label = small_font.render(
            f"기록 시간: {format_clear_time(elapsed_time)}",
            True,
            TEXT,
        )
        draw_cave_banner(
            screen,
            title,
            label,
            (screen.get_width() // 2, room_rect.top + 44),
        )
    elif game_over:
        title = title_font.render("게임 오버", True, SUCCESS_TEXT)
        draw_cave_banner(
            screen,
            title,
            small_font.render("R 다시 도전   ESC 나가기", True, TEXT),
            (screen.get_width() // 2, room_rect.top + 44),
        )
    if message:
        label = small_font.render(message, True, SUCCESS_TEXT)
        message_rect = label.get_rect(
            midbottom=(
                screen.get_width() // 2,
                controls_rect.top - MESSAGE_CONTROL_GAP,
            )
        )
        pygame.draw.rect(
            screen,
            (18, 24, 22),
            message_rect.inflate(24, 14),
            border_radius=10,
        )
        pygame.draw.rect(
            screen,
            (113, 101, 69),
            message_rect.inflate(24, 14),
            1,
            border_radius=10,
        )
        screen.blit(label, message_rect)


def main():
    global _effect_timer_font
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    pygame.display.set_caption("던전 탈출")
    clock = pygame.time.Clock()
    touch_input = touch_controls.TouchControls(screen.get_size())
    title_font = touch_controls.load_ui_font(36, bold=True)
    small_font = touch_controls.load_ui_font(22)
    _effect_timer_font = touch_controls.load_ui_font(16)
    room_rect = pygame.Rect(36, 96, 728, 438)
    floor_rect = room_rect.inflate(-18, -18)
    stage_tile_layers = tuple(
        create_stage_tile_layer(floor_rect, stage_index)
        for stage_index in range(dungeon_map.get_stage_count())
    )
    player = pygame.Rect(0, 0, PLAYER_SIZE, PLAYER_SIZE)
    player_position = pygame.Vector2()
    combat_system = combat.CombatSystem()
    stage_index = 0
    key_collected = laser_collected = final_cleared = False
    speed_remaining = laser_cooldown = elapsed = 0.0
    projectiles = []
    hostile_projectiles = []
    message = ""
    message_remaining = 0.0
    attack_remaining = 0.0
    attack_direction = pygame.Vector2(1, 0)
    facing_left = False
    reward_chest = None
    screen_shake_remaining = 0.0
    screen_shake_seed = random.Random()
    sword_sound = create_synth_sound("sword")
    laser_sound = create_synth_sound("laser")

    def show_message(text):
        nonlocal message, message_remaining
        message, message_remaining = start_message(text)

    def load_stage():
        nonlocal start_rect, exit_rect, walls, key_rects, item_rects, stage_monsters, reward_chest
        start_rect, exit_rect = dungeon_map.get_special_tiles(floor_rect, stage_index)
        walls = dungeon_map.get_wall_rects(floor_rect, stage_index)
        objects = dungeon_map.get_object_rects(floor_rect, stage_index)
        key_rects = list(objects.get("K", []))
        item_rects = {key: list(value) for key, value in objects.items() if key != "K"}
        stage_monsters = [monster_types.create_monster(kind, rect)
                          for kind, rect in dungeon_map.get_monster_spawns(floor_rect, stage_index)]
        reward_chest = None
        player.center = start_rect.center
        player_position.update(player.center)

    start_rect = exit_rect = pygame.Rect(0, 0, 1, 1)
    walls, key_rects, item_rects, stage_monsters = [], [], {}, []
    load_stage()
    warmup_surface = pygame.Surface(screen.get_size())
    draw_dungeon(
        warmup_surface,
        title_font,
        small_font,
        room_rect,
        exit_rect=exit_rect,
        stage_tile_layers=stage_tile_layers,
    )
    running = True
    game_started = False

    def restart_run(return_to_intro=False):
        nonlocal stage_index, key_collected, laser_collected, final_cleared
        nonlocal speed_remaining, laser_cooldown, elapsed, message, message_remaining
        nonlocal game_started
        stage_index = 0
        combat_system.reset(stage_monsters)
        key_collected = laser_collected = final_cleared = False
        speed_remaining = laser_cooldown = elapsed = 0.0
        projectiles.clear()
        hostile_projectiles.clear()
        message = ""
        message_remaining = 0.0
        load_stage()
        if return_to_intro:
            touch_input.reset_intro()
            game_started = False

    while running:
        dt = min(clock.tick(FPS) / 1000, 0.05)

        if not game_started:
            touch_input.draw_intro(screen)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    running = False
                elif touch_input.handle_intro_event(event):
                    game_started = True
            continue

        if final_cleared:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    running = False
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_r:
                    restart_run()
                elif touch_input.handle_clear_event(event):
                    restart_run(return_to_intro=True)
            if running and final_cleared:
                touch_input.draw_clear(screen, format_clear_time(elapsed))
            continue

        attack_remaining = max(0.0, attack_remaining - dt)
        speed_remaining = max(0.0, speed_remaining - dt)
        laser_cooldown = max(0.0, laser_cooldown - dt)
        screen_shake_remaining = max(0.0, screen_shake_remaining - dt)
        message, message_remaining = advance_message(
            message,
            message_remaining,
            dt,
        )
        if not combat_system.game_over:
            elapsed += dt
        attack_requested = False
        for event in pygame.event.get():
            if touch_input.handle_event(event):
                attack_requested = True
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE:
                attack_requested = True
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_r:
                restart_run()

        combat_system.update(dt)
        previous_hp = combat_system.hp
        if not final_cleared and not combat_system.game_over:
            direction = get_movement_direction(pygame.key.get_pressed()) + touch_input.direction
            if direction.length_squared() > 1:
                direction.normalize_ip()
            combat_system.face_direction(direction)
            facing_left = update_sprite_facing(facing_left, direction)
            blocking_monsters = [monster for monster in stage_monsters if monster.alive]
            move_player(player, player_position, direction, dt, floor_rect, walls,
                        PLAYER_SPEED * (1.6 if speed_remaining > 0 else 1.0),
                        blocking_monsters)
            if attack_requested:
                if laser_collected:
                    if laser_cooldown == 0:
                        projectiles.append(LaserProjectile(pygame.Vector2(player.center), combat_system.facing))
                        laser_cooldown = LASER_COOLDOWN
                        if laser_sound:
                            laser_sound.play()
                elif combat_system.attack(player, stage_monsters):
                    attack_remaining = ATTACK_ANIMATION_DURATION
                    attack_direction = combat_system.facing.copy()
                    if sword_sound:
                        sword_sound.play()
            contact_damage = combat_system.take_contact_damage(player, stage_monsters)
            area_damage = False
            monster_obstacles = stage_monsters + [
                player.inflate(-2 * PLAYER_COLLISION_INSET, -2 * PLAYER_COLLISION_INSET)
            ]
            for monster in stage_monsters:
                if not monster.alive:
                    continue
                if monster.update(dt, player, walls, floor_rect, PLAYER_SPEED,
                                  monster_obstacles):
                    area_damage = combat_system.take_area_damage(monster_types.MAGE_AREA_DAMAGE)
                    if area_damage:
                        show_message("광역 마법에 맞았습니다!")
                hostile_projectiles.extend(monster.drain_projectiles())
            if contact_damage or area_damage:
                screen_shake_remaining = 0.5
            for rect in list(key_rects):
                if player.colliderect(rect):
                    key_rects.remove(rect)
                    key_collected = True
                    show_message("열쇠 획득!")
            for item_type, rects in item_rects.items():
                for rect in list(rects):
                    if not player.colliderect(rect):
                        continue
                    rects.remove(rect)
                    if item_type == "H":
                        combat_system.heal()
                        show_message("회복 아이템을 획득했습니다!")
                    elif item_type == "P":
                        speed_remaining = SPEED_DURATION
                        show_message("이동 속도가 증가했습니다!")
                    elif item_type == "B":
                        combat_system.activate_shield(SHIELD_DURATION)
                        show_message("보호막 활성화!")
                    elif item_type == "G":
                        laser_collected = True
                        show_message("레이저 건 획득!")
            if can_advance_from_exit(player, exit_rect, stage_index, key_collected):
                stage_index += 1
                key_collected = False
                projectiles.clear()
                hostile_projectiles.clear()
                load_stage()
                show_message(
                    "보스 등장!"
                    if stage_index == dungeon_map.BOSS_STAGE_INDEX
                    else f"스테이지 {stage_index + 1}"
                )

        for projectile in projectiles:
            projectile.update(dt, walls)
            for monster in stage_monsters:
                if monster.alive and projectile.collides_with(monster.rect):
                    projectile.active = False
                    monster.take_damage(combat.ATTACK_DAMAGE)
                    break
        projectiles = [projectile for projectile in projectiles if projectile.active]
        for projectile in hostile_projectiles:
            projectile.update(dt, walls, floor_rect)
            if projectile.collides_with(player):
                projectile.active = False
                if combat_system.take_area_damage(projectile.damage):
                    screen_shake_remaining = 0.5
                    show_message("원거리 공격에 맞았습니다!")
        hostile_projectiles = [projectile for projectile in hostile_projectiles if projectile.active]

        if stage_index == dungeon_map.BOSS_STAGE_INDEX and reward_chest is None:
            boss = next((monster for monster in stage_monsters
                         if isinstance(monster, monster_types.SkeletonMage)), None)
            if boss is not None and not boss.alive:
                reward_chest = pygame.Rect(0, 0, 34, 28)
                reward_chest.center = boss.rect.center
                show_message("보스를 처치했습니다! 보상 상자를 획득하세요.")
        if reward_chest is not None and player.colliderect(reward_chest):
            final_cleared = True
            show_message("보상을 획득했습니다! 던전을 정복했습니다.")

        screen_shake_x = 0
        screen_shake_y = 0
        if screen_shake_remaining > 0:
            strength = 2.0 * (screen_shake_remaining / 0.5)
            screen_shake_x = screen_shake_seed.randint(-2, 2) if strength >= 1 else 0
            screen_shake_y = screen_shake_seed.randint(-2, 2) if strength >= 1 else 0

        draw_dungeon(screen, title_font, small_font, room_rect, hp=combat_system.hp,
                     game_over=combat_system.game_over, stage_index=stage_index,
                     key_collected=key_collected, laser_collected=laser_collected,
                     speed_remaining=speed_remaining, shield_remaining=combat_system.shield_remaining,
                     message=message, final_cleared=final_cleared, elapsed_time=elapsed,
                     exit_rect=exit_rect, screen_shake_x=screen_shake_x,
                     screen_shake_y=screen_shake_y,
                     stage_tile_layers=stage_tile_layers)
        for rect in key_rects:
            shake_rect = rect.move(screen_shake_x, screen_shake_y)
            draw_key(screen, shake_rect)
        for item_type, rects in item_rects.items():
            for rect in rects:
                draw_item(screen, item_type, rect.move(screen_shake_x, screen_shake_y))
        for monster in stage_monsters:
            if isinstance(monster, (monster_types.Charger, monster_types.SkeletonMage)):
                monster.draw_telegraph(screen, (screen_shake_x, screen_shake_y))
            monster.draw(screen)
        if reward_chest is not None:
            draw_reward_chest(screen, reward_chest.move(screen_shake_x, screen_shake_y))
        for projectile in projectiles:
            projectile.draw(screen)
        for projectile in hostile_projectiles:
            projectile.draw(screen, (screen_shake_x, screen_shake_y))
        if combat_system.shield_remaining > 0:
            pygame.draw.circle(screen, SHIELD_COLOR, player.center, 20, 3)
        draw_adventurer(screen, player.move(screen_shake_x, screen_shake_y), facing_left, False, 0,
                        attack_direction, attack_remaining)
        draw_sword_energy(screen, player.move(screen_shake_x, screen_shake_y), attack_direction,
                          attack_remaining)
        touch_input.draw(screen)
        pygame.display.flip()
    pygame.quit()


if __name__ == "__main__":
    main()
