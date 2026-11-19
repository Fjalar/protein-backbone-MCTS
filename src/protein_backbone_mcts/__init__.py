"""Shared helpers lifted out of the sampling scripts.

The scripts vary per symmetry and per scoring scheme, so only the pieces that
were byte-identical across them live here:

    protein_backbone_mcts.io         save_obj, load_obj
    protein_backbone_mcts.geometry   align_loop, extend_helix, get_avg_sc_neighbors, euler_to_R
    protein_backbone_mcts.symmetry   icosahedral_op, c_op
"""
