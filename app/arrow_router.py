"""Obstacle-aware routing for arrows.

The router works in millimetre scene coordinates.  It keeps the public surface
small: callers provide the source/target rectangles, the other panel rectangles
(already inflated by the desired clearance), and the requested style.  The
result is a polyline plus the resolved anchor sides/positions.
"""
from __future__ import annotations

import heapq
import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF

SIDES = ("left", "right", "top", "bottom")
STUB_MM = 2.0
BEND_PENALTY = 4.0
EPS = 1e-7


@dataclass
class Route:
    points: list[QPointF]
    from_side: str
    from_t: float
    to_side: str
    to_t: float
    routed: bool = False


def side_point(rect: QRectF, side: str, t: float) -> QPointF:
    t = max(0.0, min(1.0, float(t)))
    if side == "left":
        return QPointF(rect.left(), rect.top() + t * rect.height())
    if side == "right":
        return QPointF(rect.right(), rect.top() + t * rect.height())
    if side == "top":
        return QPointF(rect.left() + t * rect.width(), rect.top())
    return QPointF(rect.left() + t * rect.width(), rect.bottom())


def side_normal(side: str) -> QPointF:
    return {
        "left": QPointF(-1, 0), "right": QPointF(1, 0),
        "top": QPointF(0, -1), "bottom": QPointF(0, 1),
    }.get(side, QPointF(1, 0))


def side_t(rect: QRectF, side: str, point: QPointF) -> float:
    if side in ("left", "right"):
        return clamp((point.y() - rect.top()) / max(1e-6, rect.height()))
    return clamp((point.x() - rect.left()) / max(1e-6, rect.width()))


def nearest_anchor(rect: QRectF, point: QPointF) -> tuple[str, float]:
    """Return the side and normalized position closest to ``point``."""
    best: tuple[float, str, float] | None = None
    for side in SIDES:
        t = side_t(rect, side, point)
        anchor = side_point(rect, side, t)
        d = (anchor.x() - point.x()) ** 2 + (anchor.y() - point.y()) ** 2
        if best is None or d < best[0]:
            best = (d, side, t)
    assert best is not None
    return best[1], best[2]


def clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def inflate(rect: QRectF, pad: float) -> QRectF:
    return rect.adjusted(-pad, -pad, pad, pad)


def _point_inside(point: QPointF, rect: QRectF) -> bool:
    return (
        rect.left() + EPS < point.x() < rect.right() - EPS
        and rect.top() + EPS < point.y() < rect.bottom() - EPS
    )


def _segment_hits_rect(a: QPointF, b: QPointF, rect: QRectF) -> bool:
    """Strict segment/rectangle overlap; touching an edge is allowed."""
    if rect.width() <= EPS or rect.height() <= EPS:
        return False
    left, right = rect.left() + EPS, rect.right() - EPS
    top, bottom = rect.top() + EPS, rect.bottom() - EPS
    if right <= left or bottom <= top:
        return False
    dx, dy = b.x() - a.x(), b.y() - a.y()
    t0, t1 = 0.0, 1.0
    for p, q in (
        (-dx, a.x() - left), (dx, right - a.x()),
        (-dy, a.y() - top), (dy, bottom - a.y()),
    ):
        if abs(p) < 1e-12:
            if q < 0:
                return False
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return t1 > EPS and t0 < 1.0 - EPS


def _segment_clear(a: QPointF, b: QPointF, obstacles: list[QRectF]) -> bool:
    return not any(_segment_hits_rect(a, b, rect) for rect in obstacles)


def _path_clear(points: list[QPointF], obstacles: list[QRectF]) -> bool:
    return all(
        _segment_clear(points[i], points[i + 1], obstacles)
        for i in range(len(points) - 1)
    )


def _length(points: list[QPointF]) -> float:
    return sum(
        math.hypot(points[i + 1].x() - points[i].x(),
                   points[i + 1].y() - points[i].y())
        for i in range(len(points) - 1)
    )


def _dedupe(points: list[QPointF]) -> list[QPointF]:
    out: list[QPointF] = []
    for point in points:
        if not out or abs(out[-1].x() - point.x()) > EPS or abs(out[-1].y() - point.y()) > EPS:
            out.append(QPointF(point))
    return out


def _simplify(points: list[QPointF]) -> list[QPointF]:
    points = _dedupe(points)
    if len(points) < 3:
        return points
    out = [points[0]]
    for i in range(1, len(points) - 1):
        a, b, c = out[-1], points[i], points[i + 1]
        cross = (b.x() - a.x()) * (c.y() - b.y()) - (b.y() - a.y()) * (c.x() - b.x())
        if abs(cross) > 1e-6:
            out.append(b)
    out.append(points[-1])
    return out


def _stub(point: QPointF, side: str) -> QPointF:
    normal = side_normal(side)
    return point + normal * STUB_MM


def _ports(rect: QRectF, other: QRectF, side: str, t: float) -> list[tuple[str, float]]:
    if side != "auto":
        return [(side, clamp(t))]
    center = other.center()
    ports: list[tuple[str, float]] = []
    for candidate in SIDES:
        if candidate in ("left", "right"):
            projected = (center.y() - rect.top()) / max(1e-6, rect.height())
        else:
            projected = (center.x() - rect.left()) / max(1e-6, rect.width())
        projected = max(0.2, min(0.8, projected))
        values: list[float] = []
        for value in (0.5, projected, 0.25, 0.75):
            value = clamp(value)
            if all(abs(value - existing) > 1e-4 for existing in values):
                values.append(value)
        ports.extend((candidate, value) for value in values)
    return ports


def _cheap_route(a: QPointF, b: QPointF, obstacles: list[QRectF]) -> tuple[float, list[QPointF]]:
    mid_x = (a.x() + b.x()) / 2
    mid_y = (a.y() + b.y()) / 2
    candidates = [
        [a, b],
        [a, QPointF(b.x(), a.y()), b],
        [a, QPointF(a.x(), b.y()), b],
        [a, QPointF(mid_x, a.y()), QPointF(mid_x, b.y()), b],
        [a, QPointF(a.x(), mid_y), QPointF(b.x(), mid_y), b],
    ]
    best: tuple[float, list[QPointF]] | None = None
    for points in candidates:
        bends = max(0, len(points) - 2)
        score = _length(points) + bends * BEND_PENALTY
        if not _path_clear(points, obstacles):
            score += 10000.0
        if best is None or score < best[0]:
            best = (score, points)
    assert best is not None
    return best


def _curve_direct(
    a: QPointF, b: QPointF, curvature: float, obstacles: list[QRectF]
) -> list[QPointF] | None:
    if curvature <= 0.001:
        return None
    delta = b - a
    length = math.hypot(delta.x(), delta.y())
    if length < 1e-6:
        return None
    mid = QPointF((a.x() + b.x()) / 2, (a.y() + b.y()) / 2)
    normal = QPointF(-delta.y() / length, delta.x() / length)
    for sign in (1.0, -1.0):
        control = mid + normal * (curvature * length * sign)
        points = []
        for i in range(25):
            t = i / 24.0
            mt = 1.0 - t
            points.append(QPointF(
                mt * mt * a.x() + 2 * mt * t * control.x() + t * t * b.x(),
                mt * mt * a.y() + 2 * mt * t * control.y() + t * t * b.y(),
            ))
        if _path_clear(points, obstacles):
            return points
    return None


def _round_corners(points: list[QPointF], radius: float) -> list[QPointF]:
    if len(points) < 3 or radius <= 0:
        return points
    out = [QPointF(points[0])]
    for i in range(1, len(points) - 1):
        p0, p1, p2 = points[i - 1], points[i], points[i + 1]
        v1, v2 = p0 - p1, p2 - p1
        l1 = math.hypot(v1.x(), v1.y())
        l2 = math.hypot(v2.x(), v2.y())
        if l1 < 1e-6 or l2 < 1e-6:
            out.append(p1)
            continue
        d = min(radius, l1 * 0.45, l2 * 0.45)
        a = p1 + v1 * (d / l1)
        b = p1 + v2 * (d / l2)
        out.append(a)
        for step in range(1, 9):
            t = step / 8.0
            mt = 1.0 - t
            out.append(QPointF(
                mt * mt * a.x() + 2 * mt * t * p1.x() + t * t * b.x(),
                mt * mt * a.y() + 2 * mt * t * p1.y() + t * t * b.y(),
            ))
    out.append(points[-1])
    return _dedupe(out)


def _astar(
    start: QPointF,
    end: QPointF,
    obstacles: list[QRectF],
    bounds: QRectF,
    start_axis: int,
) -> list[QPointF] | None:
    xs = {bounds.left(), bounds.right(), start.x(), end.x()}
    ys = {bounds.top(), bounds.bottom(), start.y(), end.y()}
    for rect in obstacles:
        xs.update((rect.left(), rect.right()))
        ys.update((rect.top(), rect.bottom()))
    x_list = sorted(xs)
    y_list = sorted(ys)
    x_index = {round(v, 6): i for i, v in enumerate(x_list)}
    y_index = {round(v, 6): i for i, v in enumerate(y_list)}

    def index_of(value: float, table: dict[float, int]) -> int:
        key = round(value, 6)
        if key in table:
            return table[key]
        # The coordinates should have been added; keep a safe fallback.
        nearest = min(table, key=lambda candidate: abs(candidate - value))
        return table[nearest]

    sx, sy = index_of(start.x(), x_index), index_of(start.y(), y_index)
    ex, ey = index_of(end.x(), x_index), index_of(end.y(), y_index)
    if sx == ex and sy == ey:
        return [QPointF(start)]

    def node_point(ix: int, iy: int) -> QPointF:
        return QPointF(x_list[ix], y_list[iy])

    def traversable(ix: int, iy: int) -> bool:
        return not any(_point_inside(node_point(ix, iy), rect) for rect in obstacles)

    if not traversable(sx, sy) or not traversable(ex, ey):
        return None

    start_state = (sx, sy, start_axis)
    frontier: list[tuple[float, float, tuple[int, int, int]]] = []
    heapq.heappush(frontier, (0.0, 0.0, start_state))
    came_from: dict[tuple[int, int, int], tuple[int, int, int] | None] = {start_state: None}
    cost_so_far: dict[tuple[int, int, int], float] = {start_state: 0.0}

    def heuristic(ix: int, iy: int) -> float:
        return abs(x_list[ix] - end.x()) + abs(y_list[iy] - end.y())

    goal: tuple[int, int, int] | None = None
    while frontier:
        _priority, cost, state = heapq.heappop(frontier)
        ix, iy, axis = state
        if abs(cost - cost_so_far.get(state, 1e18)) > 1e-9:
            continue
        if ix == ex and iy == ey:
            goal = state
            break
        neighbours: list[tuple[int, int, int, float]] = []
        if ix > 0:
            neighbours.append((ix - 1, iy, 1, x_list[ix] - x_list[ix - 1]))
        if ix + 1 < len(x_list):
            neighbours.append((ix + 1, iy, 1, x_list[ix + 1] - x_list[ix]))
        if iy > 0:
            neighbours.append((ix, iy - 1, 2, y_list[iy] - y_list[iy - 1]))
        if iy + 1 < len(y_list):
            neighbours.append((ix, iy + 1, 2, y_list[iy + 1] - y_list[iy]))
        for nx, ny, new_axis, edge_len in neighbours:
            if not traversable(nx, ny):
                continue
            if not _segment_clear(node_point(ix, iy), node_point(nx, ny), obstacles):
                continue
            extra = BEND_PENALTY if axis and new_axis != axis else 0.0
            new_cost = cost + edge_len + extra
            new_state = (nx, ny, new_axis)
            if new_cost + 1e-9 < cost_so_far.get(new_state, 1e18):
                cost_so_far[new_state] = new_cost
                came_from[new_state] = state
                heapq.heappush(
                    frontier, (new_cost + heuristic(nx, ny), new_cost, new_state)
                )

    if goal is None:
        return None
    states = []
    state: tuple[int, int, int] | None = goal
    while state is not None:
        states.append(state)
        state = came_from.get(state)
    states.reverse()
    return _dedupe([node_point(ix, iy) for ix, iy, _axis in states])


def _route_pair(
    from_rect: QRectF, to_rect: QRectF,
    from_side: str, from_t: float,
    to_side: str, to_t: float,
    obstacles: list[QRectF], bounds: QRectF,
    style: str, curvature: float,
) -> Route:
    a = side_point(from_rect, from_side, from_t)
    b = side_point(to_rect, to_side, to_t)

    if style == "curve":
        curve = _curve_direct(a, b, curvature, obstacles)
        if curve is not None:
            return Route(curve, from_side, from_t, to_side, to_t)
    if style != "elbow" and _segment_clear(a, b, obstacles):
        return Route([a, b], from_side, from_t, to_side, to_t)

    stub_a = _stub(a, from_side)
    stub_b = _stub(b, to_side)
    axis = 1 if from_side in ("left", "right") else 2
    routed = _astar(stub_a, stub_b, obstacles, bounds, axis)
    if routed is None:
        # Try once with a larger search area before giving up.
        expanded = bounds.adjusted(-30, -30, 30, 30)
        routed = _astar(stub_a, stub_b, obstacles, expanded, axis)
    if routed is None:
        _score, cheap = _cheap_route(a, b, obstacles)
        return Route(cheap, from_side, from_t, to_side, to_t, routed=True)

    points = _simplify([a] + routed + [b])
    if style == "curve":
        for radius in (4.0, 3.0, 2.0, 1.0):
            smooth = _round_corners(points, radius)
            if _path_clear(smooth, obstacles):
                points = smooth
                break
    return Route(points, from_side, from_t, to_side, to_t, routed=True)


def route_arrow(
    from_rect: QRectF,
    to_rect: QRectF,
    from_side: str,
    from_t: float,
    to_side: str,
    to_t: float,
    obstacles: list[QRectF],
    style: str = "straight",
    curvature: float = 0.25,
) -> Route:
    """Choose anchors and a collision-free path between two panel rectangles."""
    from_ports = _ports(from_rect, to_rect, from_side, from_t)
    to_ports = _ports(to_rect, from_rect, to_side, to_t)

    pairs: list[tuple[float, str, float, str, float, list[QPointF]]] = []
    for fs, ft in from_ports:
        for ts, tt in to_ports:
            a = side_point(from_rect, fs, ft)
            b = side_point(to_rect, ts, tt)
            score, points = _cheap_route(a, b, obstacles)
            pairs.append((score, fs, ft, ts, tt, points))
    pairs.sort(key=lambda item: item[0])

    all_rects = [from_rect, to_rect] + obstacles
    union = QRectF(all_rects[0])
    for rect in all_rects[1:]:
        union = union.united(rect)
    bounds = union.adjusted(-18, -18, 18, 18)

    best: tuple[float, Route] | None = None
    # Only a handful of promising ports need the full grid search.
    for _score, fs, ft, ts, tt, _cheap in pairs[:6]:
        route = _route_pair(
            from_rect, to_rect, fs, ft, ts, tt,
            obstacles, bounds, style, curvature,
        )
        length = _length(route.points)
        bends = 0 if style == "curve" else max(0, len(route.points) - 2)
        score = length + bends * BEND_PENALTY + (0 if not route.routed else 0.5)
        if best is None or score < best[0]:
            best = (score, route)
    assert best is not None
    return best[1]
