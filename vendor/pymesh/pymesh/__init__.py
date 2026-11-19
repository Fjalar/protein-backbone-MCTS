"""Minimal stand-in for PyMesh, covering the four calls the repo scripts make.

The image ships PyMesh 2.0.2.1 (conda pkg `pymesh2-0.2.1-py36_0`): ~247 MB of
compiled C++ (CGAL/Cork/TetGen) built for CPython 3.6, which cannot be imported
by the uv environment and is not installable from PyPI.  `C_sym.py` and
`fill_shapes.py` only need

    pymesh.load_mesh(path)                      -> Mesh(vertices, faces)
    pymesh.form_mesh(vertices, faces)           -> Mesh
    pymesh.save_mesh_raw(path, vertices, faces)
    pymesh.compute_winding_number(mesh, queries, engine='fast_winding_number')

so this shim implements exactly those.  Mesh I/O uses trimesh (same 3.9.12 as
the image); the winding number is computed exactly from per-triangle solid
angles instead of PyMesh's fast-multipole approximation.  Both give 1 inside
and 0 outside a closed mesh; the exact version converges to the same value
(the scripts only test `> 0.99`).
"""

import numpy as np
import trimesh

__all__ = ['Mesh', 'load_mesh', 'form_mesh', 'save_mesh_raw', 'compute_winding_number']


class Mesh(object):
    def __init__(self, vertices, faces):
        self.vertices = np.asarray(vertices, dtype=np.float64)
        self.faces = np.asarray(faces, dtype=np.int32)

    @property
    def num_vertices(self):
        return len(self.vertices)

    @property
    def num_faces(self):
        return len(self.faces)

    def __repr__(self):
        return '<pymesh shim Mesh: %d vertices, %d faces>' % (self.num_vertices, self.num_faces)


def load_mesh(source, *args, **kwargs):
    """Accept a path (obj/stl/ply/off...) or return an already-loaded Mesh."""
    if isinstance(source, Mesh):
        return source
    if hasattr(source, 'vertices') and hasattr(source, 'faces'):
        return Mesh(source.vertices, source.faces)
    tm = trimesh.load(str(source), process=False)
    if not isinstance(tm, trimesh.Trimesh):
        raise ValueError('%s did not contain a single mesh' % source)
    return Mesh(tm.vertices, tm.faces)


def form_mesh(vertices, faces):
    return Mesh(vertices, faces)


def save_mesh_raw(path, vertices, faces):
    trimesh.Trimesh(vertices=np.asarray(vertices, dtype=np.float64),
                    faces=np.asarray(faces), process=False).export(str(path))


def compute_winding_number(mesh, queries, engine=None, **kwargs):
    """Exact generalized winding number (Van Oosterom-Strackee solid angles)."""
    if not isinstance(mesh, Mesh):
        mesh = load_mesh(mesh)
    q = np.asarray(queries, dtype=np.float64).reshape(-1, 3)
    tri = mesh.vertices[mesh.faces]                      # (m, 3, 3)
    out = np.empty(len(q))
    # keep the (chunk x faces x 3) temporaries small
    step = max(1, int(4e6 // max(len(tri), 1)))
    for lo in range(0, len(q), step):
        p = q[lo:lo + step][:, None, :]                  # (c, 1, 3)
        a = tri[None, :, 0, :] - p
        b = tri[None, :, 1, :] - p
        c = tri[None, :, 2, :] - p
        la, lb, lc = (np.linalg.norm(x, axis=-1) for x in (a, b, c))
        num = np.einsum('cij,cij->ci', a, np.cross(b, c))
        den = (la * lb * lc + np.einsum('cij,cij->ci', a, b) * lc
               + np.einsum('cij,cij->ci', b, c) * la
               + np.einsum('cij,cij->ci', c, a) * lb)
        out[lo:lo + step] = 2.0 * np.arctan2(num, den).sum(axis=1) / (4.0 * np.pi)
    return out
