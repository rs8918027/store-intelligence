"""Zone polygons and entry-line crossing helpers."""

from __future__ import annotations


def point_in_polygon(px: float, py: float, polygon: list[list[float]]) -> bool:
    """Ray-casting test; polygon vertices as [x, y] normalized 0-1."""
    inside = False
    n = len(polygon)
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        if ((yi > py) != (yj > py)) and (
            px < (xj - xi) * (py - yi) / (yj - yi + 1e-12) + xi
        ):
            inside = not inside
        j = i
    return inside


def line_side(px: float, py: float, line: list[list[float]]) -> float:
    """Signed cross product; sign flip defines inside/outside."""
    (x1, y1), (x2, y2) = line[0], line[1]
    return (x2 - x1) * (py - y1) - (y2 - y1) * (px - x1)


def crossed_line(
    prev: tuple[float, float],
    curr: tuple[float, float],
    line: list[list[float]],
) -> bool:
    return line_side(*prev, line) * line_side(*curr, line) < 0


def foot_point(bbox: tuple[float, float, float, float]) -> tuple[float, float]:
    """Bottom-center of bbox in normalized coords."""
    x1, y1, x2, y2 = bbox
    return (0.5 * (x1 + x2), y2)


def denorm_bbox(
    bbox_xyxy: list[float], width: int, height: int
) -> tuple[float, float, float, float]:
    x1, y1, x2, y2 = bbox_xyxy
    return (x1 / width, y1 / height, x2 / width, y2 / height)
