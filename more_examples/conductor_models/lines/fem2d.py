"""Independent 2D check of the conductor models: finite elements (second-order triangles, magnetic vector potential),
shares no code or method with peec2d.py. Strip w x t at height h above an ideal ground (or isolated in a round shell).

    air:        div(1/mu grad A) = 0
    metal:      1/mu lap A = -sigma (V - j w A)
    surface:    metal removed, current per length (V - j w A)/Zs on its outline
V = 1 per unit length, I = total current, Z' = 1/I. Symmetry at x = 0 (half model)."""
import sys, numpy as np, gmsh
import scipy.sparse as sp, scipy.sparse.linalg as spl
MU0 = 4e-7*np.pi; UM = 1e-6


def mesh(w, t, h, filled, hs, far=None, shape='rect', r=0.0):
    """hs: element size at the metal outline (um); returns nodes and second-order elements"""
    far = far or 40*max(w, h, t)
    gmsh.initialize(readConfigFiles=False); gmsh.option.setNumber('General.Verbosity', 1)
    m = gmsh.model; o = m.occ
    air = o.addRectangle(0, 0, 0, far, far)
    if shape == 'rect':
        strip = o.addRectangle(-w/2, h, 0, w, t, roundedRadius=r)
    else:                                            # round wire, radius w/2, centre at h+w/2
        strip = o.addDisk(0, h+w/2, 0, w/2, w/2)
    half = o.addRectangle(0, h-1, 0, w, max(t, w)+2)
    s, _ = o.intersect([(2, strip)], [(2, half)])
    out, mp = o.fragment([(2, air)], s)
    o.synchronize()
    met = [d[1] for d in mp[1]]
    aira = [d[1] for d in mp[0] if d[1] not in met]
    bm = m.getBoundary([(2, x) for x in met], oriented=False)
    outline = []
    for _, c in bm:
        b = m.getBoundingBox(1, c)
        if b[3] > 1e-6: outline.append(c)            # not the symmetry line x = 0
    m.addPhysicalGroup(2, aira, 1)
    if filled: m.addPhysicalGroup(2, met, 2)
    m.addPhysicalGroup(1, outline, 3)
    pts = [p[1] for p in m.getBoundary([(1, c) for c in outline], combined=False, oriented=False)]
    f = m.mesh.field
    d = f.add('Distance'); f.setNumbers(d, 'CurvesList', outline); f.setNumber(d, 'Sampling', 2000)
    e = f.add('MathEval'); f.setString(e, 'F', f'{hs}+0.25*F{d}')
    fl = [e]
    if shape == 'rect' and r == 0:                  # finer towards the corners
        cp = [p for p in set(pts) if m.getValue(0, p, [])[0] > 1e-6]
        d2 = f.add('Distance'); f.setNumbers(d2, 'PointsList', cp)
        e2 = f.add('MathEval'); f.setString(e2, 'F', f'{hs}/40+0.2*F{d2}'); fl.append(e2)
    mn = f.add('Min'); f.setNumbers(mn, 'FieldsList', fl); f.setAsBackgroundMesh(mn)
    for k in ('MeshSizeExtendFromBoundary', 'MeshSizeFromPoints', 'MeshSizeFromCurvature'): gmsh.option.setNumber('Mesh.'+k, 0)
    m.mesh.generate(2); m.mesh.setOrder(2)
    tags, xyz, _ = m.mesh.getNodes()
    idx = np.zeros(int(tags.max())+1, int); idx[tags.astype(int)] = np.arange(len(tags))
    P = xyz.reshape(-1, 3)[:, :2]
    def el(dim, g, n):
        r_ = []
        for ent in m.getEntitiesForPhysicalGroup(dim, g):
            ty, _, nn = m.mesh.getElements(dim, ent)
            for a, b in zip(ty, nn): r_.append(idx[b.astype(int)].reshape(-1, n))
        return np.vstack(r_)
    Ta = el(2, 1, 6); Tm = el(2, 2, 6) if filled else None; E = el(1, 3, 3)
    gmsh.finalize()
    return P, Ta, Tm, E, far


# 6-point rule (degree 4)
a1, b1, w1 = 0.445948490915965, 0.108103018168070, 0.223381589678011
a2, b2, w2 = 0.091576213509771, 0.816847572980459, 0.109951743655322
QP = np.array([[a1, a1], [a1, b1], [b1, a1], [a2, a2], [a2, b2], [b2, a2]]); QW = np.array([w1]*3+[w2]*3)/2


def shp(x, y):
    L = np.array([1-x-y, x, y]); dL = np.array([[-1, -1], [1, 0], [0, 1.]])
    N = np.array([L[0]*(2*L[0]-1), L[1]*(2*L[1]-1), L[2]*(2*L[2]-1), 4*L[0]*L[1], 4*L[1]*L[2], 4*L[2]*L[0]])
    dN = np.array([(4*L[i]-1)*dL[i] for i in range(3)]+[4*(L[i]*dL[j]+L[j]*dL[i]) for i, j in ((0, 1), (1, 2), (2, 0))])
    return N, dN


def tri(P, T):
    n = len(P); K = np.zeros((len(T), 6, 6)); M = K.copy(); F = np.zeros((len(T), 6)); X = P[T]
    for (x, y), q in zip(QP, QW):
        N, dN = shp(x, y)
        J = np.einsum('kij,ia->kaj', X, dN); det = np.linalg.det(J); G = np.einsum('kab,ib->kia', np.linalg.inv(J), dN)
        q = q*np.abs(det)
        K += np.einsum('k,kia,kja->kij', q, G, G); M += np.einsum('k,i,j->kij', q, N, N); F += np.outer(q, N)
    I = np.repeat(T, 6, 1).ravel(); Jn = np.tile(T, (1, 6)).ravel()
    return (sp.csr_matrix((K.ravel(), (I, Jn)), (n, n)), sp.csr_matrix((M.ravel(), (I, Jn)), (n, n)),
            np.bincount(T.ravel(), F.ravel(), n))


def line(P, E, weight=None):
    n = len(P); g, wg = np.polynomial.legendre.leggauss(4); g = (g+1)/2; wg = wg/2
    X = P[E]; L = np.linalg.norm(X[:, 1]-X[:, 0], axis=1); M = np.zeros((len(E), 3, 3), complex); F = np.zeros((len(E), 3), complex)
    for s, q in zip(g, wg):
        N = np.array([(1-s)*(1-2*s), s*(2*s-1), 4*s*(1-s)])
        p = np.einsum('i,kij->kj', N, X); c = np.ones(len(E)) if weight is None else weight(p[:, 0], p[:, 1])
        M = M + np.einsum('k,i,j->kij', q*L*c, N, N); F = F + np.outer(q*L*c, N)
    I = np.repeat(E, 3, 1).ravel(); J = np.tile(E, (1, 3)).ravel()
    return sp.csr_matrix((M.ravel(), (I, J)), (n, n)), np.bincount(E.ravel(), F.real.ravel(), n)+1j*np.bincount(E.ravel(), F.imag.ravel(), n)


def solve(P, Ta, Tm, E, far, f, sigma, zs=None):
    """zs None: filled metal; else a function zs(f, x, y) in ohm per square"""
    w = 2*np.pi*f; n = len(P)
    Ka, _, _ = tri(P, Ta)
    if zs is None:
        Km, Mm, Fm = tri(P, Tm)
        A = (Ka+Km)/MU0 + 1j*w*sigma*Mm*UM**2; b = sigma*Fm*UM**2+0j; tot = b
    else:
        M, F = line(P, E, lambda x, y: 1/zs(f, x, y))
        A = Ka/MU0 + 1j*w*M*UM; b = F*UM+0j; tot = b
    fix = (np.abs(P[:, 1]) < 1e-9) | (np.abs(P[:, 0]-far) < 1e-6*far) | (np.abs(P[:, 1]-far) < 1e-6*far)
    used = np.zeros(n, bool); used[Ta.ravel()] = True
    if zs is None: used[Tm.ravel()] = True
    fr = np.where(used & ~fix)[0]
    x = np.zeros(n, complex); x[fr] = spl.spsolve(A.tocsc()[fr][:, fr], b[fr])
    # I = sum over metal of (V - jwA)
    I = tot.sum() - 1j*w*(tot @ x)
    return 1/(2*I), x


def slab(f, sigma, t):
    """Palace's Conductivity boundary, thickness t in um (0 = thick metal)"""
    g = (1+1j)*np.sqrt(np.pi*f*MU0*sigma)
    return g/sigma/(np.tanh(g*t*UM/2) if t else 1)


if __name__ == '__main__':
    sg = 3.03e7
    # 1. exact case: round wire far above the ground, against the Bessel solution
    from scipy.special import ive
    a = 1.5
    for f in (1e9, 30e9, 150e9):
        dl = np.sqrt(1/(np.pi*f*MU0*sg))/UM
        Zf = solve(*mesh(2*a, 2*a, 60, True, min(.1, dl/4), shape='disk'), f, sg)[0]
        Zs = solve(*mesh(2*a, 2*a, 60, False, .1, shape='disk'), f, sg, lambda f, x, y: slab(f, sg, 0)+0*x)[0]
        k = np.sqrt(1j*2*np.pi*f*MU0*sg)*a*UM
        ex = (k/a/UM/sg/(2*np.pi*a*UM)*ive(0, k)/ive(1, k)).real
        print(f'round wire {f/1e9:5.0f} GHz: exact R {ex:9.2f} ohm/m, filled {Zf.real/ex:.4f}, thick-metal surface impedance {Zs.real/ex:.4f} of it')
