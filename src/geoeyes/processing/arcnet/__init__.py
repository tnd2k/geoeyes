"""Arc network solution (``[arcnet]``; docs/en/research/nisar-ql6.md, N3): points joined by the edges of a Delaunay
network, the velocity difference of every edge estimated from its wrapped phase by a periodogram (temporal
unwrapping of short arcs, no spatial unwrapping of any date), integrated over the network by weighted least squares.

    solve.py     periodogram of the edges, noise threshold, bridging of disconnected parts, integration
    runner.py    the engine on a StackStore, output in the ``ps_run`` layout
"""
