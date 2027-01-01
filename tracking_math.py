"""Position-only geometry. World coordinates follow KineForge's camera input convention."""
import numpy as np

JOINTS = {
    "Hips": ((23, 24), (0.5, 0.5)),
    "Chest": ((11, 12, 23, 24), (.35, .35, .15, .15)),
    "LeftKnee": ((25,), (1.,)), "RightKnee": ((26,), (1.,)),
    "LeftAnkle": ((27,), (1.,)), "RightAnkle": ((28,), (1.,)),
    "LeftFoot": ((31,), (1.,)), "RightFoot": ((32,), (1.,)),
}

def confidence(landmarks, ids):
    return float(np.min(landmarks[list(ids), 3]))

def relative(landmarks):
    return landmarks[:, :3] - landmarks[[2, 5], :3].mean(axis=0)

def fit_alignment(src, dst):
    """Fit scale and proper rotation with the origin pinned to the headset."""
    a, b = np.asarray(src, float), np.asarray(dst, float)
    if a.shape != b.shape or a.ndim != 2 or a.shape[1] != 3 or len(a) < 30:
        raise ValueError("Not enough calibration samples.")
    if not (np.isfinite(a).all() and np.isfinite(b).all()):
        raise ValueError("Invalid calibration samples.")
    u, singular, vt = np.linalg.svd(a.T @ b)
    if singular[1] < 0.02:
        raise ValueError("Move both arms in different directions during calibration.")
    sign = np.eye(3)
    sign[-1, -1] = np.sign(np.linalg.det(vt.T @ u.T))
    r = vt.T @ sign @ u.T
    scale = float(np.sum(singular * np.diag(sign)) / np.sum(a*a))
    if not .7 <= scale <= 1.4:
        raise ValueError("Scale outside 0.7–1.4. Check your view and height.")
    error = float(np.sqrt(np.mean(np.sum((a @ r.T * scale - b)**2, axis=1))))
    if error > .12:
        raise ValueError(f"Alignment error {error*100:.0f} cm; need 12 cm or better.")
    return r, scale, error

def candidates(landmarks, alignment, head, threshold=.65):
    if landmarks.shape != (33,4) or not np.isfinite(landmarks).all() or confidence(landmarks,(2,5)) < .3:
        return {}
    r, scale, error = alignment
    rel = relative(landmarks)
    result={}
    for joint,(ids,weights) in JOINTS.items():
        cf=confidence(landmarks,ids)
        if cf < threshold: continue
        v=np.average(rel[list(ids)],axis=0,weights=weights)
        if np.linalg.norm(v) > 2.5: continue
        p=np.asarray(head)+r@v*scale
        result[joint]=(p,cf*max(.6,1-error*2))
    return result

def fuse(views, tolerance=.25):
    """Reject disagreements rather than average physically inconsistent bodies."""
    out=[]
    for joint in JOINTS:
        samples=[v[joint] for v in views if joint in v]
        if not samples: continue
        if len(samples)>1 and any(np.linalg.norm(a[0]-b[0])>tolerance for i,a in enumerate(samples) for b in samples[i+1:]):
            continue
        weights=[s[1]**2 for s in samples]
        point=np.average([s[0] for s in samples],axis=0,weights=weights)
        cf=float(min(.85,max(s[1] for s in samples)))
        if cf>=.55:
            out.append(dict(joint=joint,position=point.tolist(),confidence=cf))
    return out
