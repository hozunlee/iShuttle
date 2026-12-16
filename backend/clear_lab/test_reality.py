import numpy as np
import pytest

from clear_lab import analysis, flight


def test_no_clear():
    assert (
        analysis.best_clear(
            [
                {"kind": k, "score": 98}
                for k in ["드리븐 클리어", "판정 보류", "경계 구간", "아웃 예상"]
            ]
        )
        is None
    )


def test_best():
    assert (
        analysis.best_clear([{"kind": "하이클리어", "score": i} for i in [52, 89, 89]])
        == 1
    )


def test_lane():
    class Court:
        cx = 480

        def floor(self, x, y):
            return [(x - 480) / 60, -4]

    a = np.tile([350.0, 400.0, 1.0], (17, 1))
    a[[5, 6], 1] = 310
    b = a.copy()
    b[:, 0] = 610
    assert analysis.pick([a, b], "left", Court(), 960, 540)[0] is a
    assert analysis.pick([a, b], "right", Court(), 960, 540)[0] is b


def test_rubric():
    def grade(x, y, h=6):
        return analysis.grade({"path": [[x, y, 0]], "peak": h}, target=0)

    assert grade(0, 6.5) == ("하이클리어", 100)
    assert grade(0, 6.5)[1] > grade(0, 4.8)[1] > grade(0, 3.5)[1]
    assert grade(0, 6.5)[1] > grade(2, 6.5)[1]
    assert grade(0, 6.5)[1] > grade(0, 6.5, 4.6)[1]
    assert grade(0, 6.9)[1] == 0


def test_return():
    # TrackNetV3 00005, measured image trace around #5. Occluded apex and early return.
    points = np.full((75, 2), np.nan)
    points[4:14] = [
        [361, 76],
        [358, 55],
        [358, 55],
        [356, 40],
        [354, 29],
        [353, 19],
        [352, 12],
        [352, 7],
        [352, 7],
        [351, 3],
    ]
    points[19:46] = [
        [351, 0],
        [351, 0],
        [352, 3],
        [353, 6],
        [354, 10],
        [354, 10],
        [354, 15],
        [355, 20],
        [356, 26],
        [357, 32],
        [359, 39],
        [359, 39],
        [360, 46],
        [361, 54],
        [362, 62],
        [363, 70],
        [364, 78],
        [364, 78],
        [366, 87],
        [367, 96],
        [368, 130],
        [360, 123],
        [354, 138],
        [354, 138],
        [351, 148],
        [347, 160],
        [344, 170],
    ]
    cam = flight.baselines(960, 540, [[330, 207], [634, 207], [225, 493], [739, 493]])
    result = flight.reconstruct(cam, points, 30, [-1.3, -5.2], [-2.35, 5.9])
    assert result["returned"] and result["duration"] == pytest.approx(1.3, abs=0.1)
    _x, y, z = result["path"][-1]
    assert 5.1 < y < 7.0 and z > 1.5
    assert analysis.grade(result)[0] == "하이클리어"


def test_gaps():
    from clear_lab.shuttle import bridge

    xy = np.full((70, 2), np.nan)
    xy[2:7] = [44, 45]
    xy[35] = [42, 46]
    assert np.isnan(bridge(xy)[15]).all()
    assert flight.reconstruct(None, xy, 30, [0, -5], None) is None


def test_target():
    start = [0, -5, 2.65]
    assert flight.target_angle(start, 12, 0) is None
    angle = flight.target_angle(start, 43, 0)
    assert 25 < angle < 65
    assert flight.target_angle(start, 43, 2.5) < angle
    rad = np.radians(angle)
    path = flight.flight(
        [0, 43 * np.cos(rad), 43 * np.sin(rad)], np.arange(0, 4, 0.005), start
    )
    assert path[np.where(path[:, 2] <= 0)[0][0], 1] == pytest.approx(6.7, abs=0.15)


@pytest.mark.parametrize(
    "delta,expected", [(-0.34, "머리 뒤"), (0.03, "머리 위"), (0.35, "머리 앞")]
)
def test_contact(delta, expected):
    assert analysis.contact_verdict([], None).endswith("보류")
    assert "보류" in analysis.contact_verdict([0.4, -0.4], delta)
    assert expected in analysis.contact_verdict([delta, delta + 0.02], delta)


def test_auto_court():
    import cv2

    from clear_lab.court import detect

    frame = np.zeros((540, 960, 3), np.uint8)
    assert detect(frame) is None
    for y, x in [
        (207, 330),
        (217, 325),
        (276, 306),
        (356, 275),
        (466, 235),
        (493, 225),
    ]:
        cv2.line(frame, (x, y), (964 - x, y), (255, 255, 255), 2)
    for a, b in ((330, 225), (634, 739)):
        cv2.line(frame, (a, 207), (b, 493), (255, 255, 255), 2)
    np.testing.assert_allclose(
        np.array(detect(frame)) * [960, 540],
        [[330, 207], [634, 207], [225, 493], [739, 493]],
        atol=4,
    )


def test_one_reel():
    holds = [{"kind": "판정 보류", "score": None, "lift": i} for i in [0.7, 1.1]]
    assert analysis.reel_index([], None) is None
    assert analysis.reel_index(holds, None) == 1
    assert (
        analysis.reel_index(
            [{"kind": "하이클리어", "score": 80, "lift": 0.75}, *holds], 0
        )
        == 0
    )


def test_short_high_ball_not_best_and_out_has_breakdown():
    f = {"path": [[0, 7, 0]], "peak": 6}
    assert analysis.grade(f)[1] == 0
    assert f["points"] == {"depth": 0, "height": 0, "aim": 0}
    assert analysis.grade({"path": [[0, 3.5, 0]], "peak": 6})[0] != "하이클리어"


def test_best_requires_rear_court():
    assert (
        analysis.grade({"path": [[0, 5.93, 2]], "returned": True, "peak": 5})[0]
        != "하이클리어"
    )


def test_forecourt_lift_is_not_a_clear():
    f = {"path": [[1, -1.47, 2.4], [-2, 6.38, 2.61]], "peak": 4.8, "returned": True}
    assert analysis.grade(f) == ("전위 타구", None)


def test_straight_downward_return():
    track = np.full((46, 2), np.nan)
    track[27:] = [
        [340, 47],
        [341, 53],
        [341, 59],
        [342, 66],
        [342, 66],
        [342, 73],
        [343, 80],
        [344, 89],
        [345, 97],
        [345, 105],
        [345, 105],
        [344, 123],
        [339, 143],
        [336, 159],
        [334, 172],
        [332, 185],
        [332, 185],
        [331, 196],
        [329, 209],
    ]
    assert flight.reversal(track, 30) == pytest.approx(37, abs=2)


def test_review_prefers_evidence_over_wrist_height():
    items = [
        {"kind": "전위 타구", "score": None, "lift": 1.5},
        {"kind": "경계 구간", "score": 80, "lift": 1},
    ]
    assert analysis.reel_index(items, None) == 1


def test_forecourt_excludes_target_advice():
    f = {"path": [[1, -1.47, 2.4], [-2, 6.38, 2.61]], "peak": 4.8, "returned": True}
    assert analysis.grade(f)[1] is None and "points" not in f


def test_replay_uses_corrected_frame(monkeypatch):
    k = np.zeros((17, 3))
    k[[5, 6]] = [100, 150, 1]
    k[[11, 12]] = [100, 220, 1]
    k[10] = [110, 80, 1]
    later = k.copy()
    later[10, 1] = 100
    records = [(0.0, k, None), (0.0667, later, None)]
    monkeypatch.setattr(
        analysis, "location", lambda c, k: [0, -4] if k is not None else None
    )

    class Cam:
        def project(self, p):
            return np.array([110, 80])

    def fit(cam, sample, *args):
        if len(sample) == 28:
            return {"path": [[0, -4, 2.6], [0, 6.3, 0]], "peak": 5.6, "speed": 42}

    monkeypatch.setattr(analysis, "reconstruct", fit)
    items = analysis.shots(
        records, [(i / 30, [(300, 400 - i)]) for i in range(30)], Cam(), 960, 540, 1, 1
    )
    assert items[0]["t"] == 0.0667
    assert items[0]["lift"] == analysis.arm(later, 1)["lift"]


def test_goal_angle_agrees_with_adaptive_solver():
    # Independent integration of the same drag law, not the athlete's true speed.
    from scipy.integrate import solve_ivp

    s = [-1.562, -5.349, 2.525]
    speed = 42.73
    angle = np.radians(flight.target_angle(s, speed, -2.35))

    def derivative(t, p):
        vx, vz = p[2:]
        drag = 0.205 * np.hypot(vx, vz)
        return [vx, vz, -drag * vx, -drag * vz - 9.81]

    ref = solve_ivp(
        derivative,
        [0, 4],
        [0, s[2], speed * np.cos(angle), speed * np.sin(angle)],
        events=lambda t, p: p[1],
        rtol=1e-9,
        atol=1e-10,
    )
    assert ref.y_events[0][0, 0] == pytest.approx(
        np.hypot(-2.35 - s[0], 6.7 - s[1]), abs=0.01
    )
