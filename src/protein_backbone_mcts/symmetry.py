"""Symmetry operations shared by the cage scripts.

`icosahedral_op` was identical in I/O/T/quasisym and `c_op` in C_sym and
pore_closure. The transform list is now an explicit argument instead of a
default that captured each script's module-level `icosa_xforms`.
"""

import math

import numpy as np

import npose_util as nu

from .geometry import euler_to_R

def icosahedral_op(pt_set, icosa_xform_set):  # icosahedral symmetry operations

    i_out = []
    for xform in icosa_xform_set:
        i_out.append(nu.xform_npose(xform, pt_set))
    
    return np.concatenate(tuple(i_out))


def c_op(pt_set,c_num): # Cn symmetry operations
    
    # translation
    trans = [0,0,0]
    
    angle_inc = math.pi*2 / c_num
    concat_list = [pt_set]
    
    for i in range(c_num - 1):
        
        # rotation around z axis centered at origin -- for Rosetta Z sym scripts
        rot = euler_to_R(0,0,angle_inc*(i+1))

        # make xform from translation, rotation
        pre = np.concatenate((rot,np.array([[0,0,0]])), axis=0)
        xform = np.concatenate((pre,np.array([[trans[0]],[trans[1]],[trans[2]],[1]])), axis=1)

        # add it to list
        concat_list.append(nu.xform_npose(xform, pt_set))
    
    return np.concatenate(tuple(concat_list))
