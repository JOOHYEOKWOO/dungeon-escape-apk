from collections import deque

import pygame


DUNGEON_MAP = [
    "###############",
    "#S....#...K...#",
    "#.###.#.###.#.#",
    "#.#...#...#.#G#",
    "#.#.#####.#.#.#",
    "#.#P....#.#.#.#",
    "#.#####.#.H.#.#",
    "#...B.#.....E.#",
    "###############",
]

BOSS_ROOM_MAP = [
    "#################",
    "#...............#",
    "#...............#",
    "#...............#",
    "#...............#",
    "#S..............#",
    "#...............#",
    "#...............#",
    "#...............#",
    "#...............#",
    "#################",
]

STAGE_MAPS = (
    DUNGEON_MAP,
    [
        "###################",
        "#S....#...........#",
        "#.###.#.#########.#",
        "#...#.#.....G.#...#",
        "#.#.#.#######.#.#.#",
        "#.#.#.....H...#.#.#",
        "#.#.#####.###.#.#.#",
        "#.#.....#...#.#...#",
        "#.#####.###.#####.#",
        "#.....P..K#.......#",
        "#.###.#...#....E..#",
        "#.....#..........B#",
        "#...###.##########.",
        "###################",
    ],
    [
        "####################",
        "#S....#............#",
        "#.###.#.##########.#",
        "#.#H#.#........#...#",
        "#.#.#.######.#.#.#.#",
        "#...#......#.#.#.#.#",
        "#.########.#.#...#.#",
        "#........#.#.###.#.#",
        "####.###.#.#.....#.#",
        "#..P...#.#.#####.#.#",
        "#.###K.#.#.....#.#.#",
        "#...#...#.###G.#.#.#",
        "#B..#####...#.....E#",
        "####################",
    ],
    BOSS_ROOM_MAP,
)

MONSTER_SPAWNS_BY_STAGE = (
    (("goblin", 13, 1), ("goblin", 10, 7)),
    (("goblin", 7, 5), ("skeleton_archer", 14, 11)),
    (("goblin", 6, 5), ("skeleton_archer", 14, 10), ("charger", 6, 9)),
    (("skeleton_mage", 13, 5),),
)

TILE_SIZE = 40
BOSS_STAGE_INDEX = 3


def get_stage_count():
    return len(STAGE_MAPS)


def get_stage_map(stage_index):
    return STAGE_MAPS[max(0, min(stage_index, get_stage_count() - 1))]


def get_map_size(stage_index=0):
    stage_map = get_stage_map(stage_index)
    return len(stage_map[0]), len(stage_map)


def get_tile_size(stage_index=0, floor_rect=None):
    if stage_index == 0:
        preferred_size = 40
    else:
        preferred_size = 32 if stage_index >= BOSS_STAGE_INDEX else 30
    if floor_rect is None:
        return preferred_size
    map_width, map_height = get_map_size(stage_index)
    fitting_size = min(
        floor_rect.width // map_width,
        floor_rect.height // map_height,
    )
    return max(1, min(preferred_size, fitting_size))


def get_tile_origin(floor_rect, stage_index=0):
    map_width, map_height = get_map_size(stage_index)
    tile_size = get_tile_size(stage_index, floor_rect)
    return pygame.Vector2(
        floor_rect.centerx - map_width * tile_size / 2,
        floor_rect.centery - map_height * tile_size / 2,
    )


def tile_rect(column, row, floor_rect, stage_index=0):
    origin = get_tile_origin(floor_rect, stage_index)
    tile_size = get_tile_size(stage_index, floor_rect)
    return pygame.Rect(
        round(origin.x + column * tile_size),
        round(origin.y + row * tile_size),
        tile_size,
        tile_size,
    )


def get_special_tiles(floor_rect, stage_index=0):
    start = exit_tile = None
    for row, line in enumerate(get_stage_map(stage_index)):
        for column, tile in enumerate(line):
            if tile == "S":
                start = tile_rect(column, row, floor_rect, stage_index)
            elif tile == "E":
                exit_tile = tile_rect(column, row, floor_rect, stage_index)
    return start, exit_tile


def get_wall_rects(floor_rect, stage_index=0):
    return [
        tile_rect(column, row, floor_rect, stage_index)
        for row, line in enumerate(get_stage_map(stage_index))
        for column, tile in enumerate(line)
        if tile == "#"
    ]


def get_object_rects(floor_rect, stage_index=0):
    if stage_index >= BOSS_STAGE_INDEX:
        return {}

    grid = get_stage_map(stage_index)
    start = exit_tile = None
    source_cells = {}
    for row, line in enumerate(grid):
        for column, tile in enumerate(line):
            if tile == "S":
                start = (row, column)
            elif tile == "E":
                exit_tile = (row, column)
            elif tile in ("K", "H", "P", "B", "G"):
                source_cells.setdefault(tile, []).append((row, column))

    if start is None:
        raise ValueError(f"Stage {stage_index + 1} has no player start tile")

    distances = {start: 0}
    queue = deque([start])
    while queue:
        row, column = queue.popleft()
        for row_delta, column_delta in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            neighbor = (row + row_delta, column + column_delta)
            next_row, next_column = neighbor
            if (
                0 <= next_row < len(grid)
                and 0 <= next_column < len(grid[next_row])
                and grid[next_row][next_column] != "#"
                and neighbor not in distances
            ):
                distances[neighbor] = distances[(row, column)] + 1
                queue.append(neighbor)

    spawn_cells = {
        (row, column)
        for _, column, row in MONSTER_SPAWNS_BY_STAGE[
            max(0, min(stage_index, len(MONSTER_SPAWNS_BY_STAGE) - 1))
        ]
    }
    eligible_cells = [
        cell
        for cell in distances
        if cell != start
        and cell != exit_tile
        and cell not in spawn_cells
        and distances[cell] >= 3
    ]

    selected_cells = []
    objects = {}
    for item_type in ("K", "H", "P", "B", "G"):
        if item_type not in source_cells and not (
            item_type == "K" and stage_index < BOSS_STAGE_INDEX
        ):
            continue

        candidates = [
            cell for cell in source_cells.get(item_type, [])
            if cell in eligible_cells
        ]
        candidates.extend(
            sorted(
                (cell for cell in eligible_cells if cell not in candidates),
                key=lambda cell: (-distances[cell], cell),
            )
        )
        selected = next(
            (
                cell
                for cell in candidates
                if all(
                    abs(cell[0] - other[0]) + abs(cell[1] - other[1]) >= 3
                    for other in selected_cells
                )
            ),
            None,
        )
        if selected is None:
            raise ValueError(
                f"Stage {stage_index + 1} has no reachable placement for {item_type}"
            )

        selected_cells.append(selected)
        row, column = selected
        objects[item_type] = [
            tile_rect(column, row, floor_rect, stage_index)
        ]

    return objects


def get_monster_spawns(floor_rect, stage_index=0):
    """Return (monster kind, tile rect) pairs for the selected stage."""
    spawns = MONSTER_SPAWNS_BY_STAGE[
        max(0, min(stage_index, len(MONSTER_SPAWNS_BY_STAGE) - 1))
    ]
    return [
        (kind, tile_rect(column, row, floor_rect, stage_index))
        for kind, column, row in spawns
    ]
