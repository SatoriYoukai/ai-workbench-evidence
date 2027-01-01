# Symmetries of the 1,060-contact graph

For the exact rank-24 code in [the rigidity note](../Rigidity/rigidity.pdf), the full group of spherical isometries preserving the code is isomorphic to \(\mathrm{AGL}(1,5)\times C_2\), of order 40. Its contact graph has exactly the same automorphism group. Rounding can destroy these symmetries.

The [root check](../Rigidity/verify_root.py) identifies the contact edges with the support of the positive weights. The two [given permutations](../Rigidity/symmetry.json) generate a group of order 40 preserving the Gram matrix by its construction. A Gram-preserving permutation of spanning vectors induces a unique orthogonal map. Indeed its linear action on formal combinations preserves squared lengths, hence also all linear relations. Conversely every isometry preserving the code preserves the contact graph.

Start with one color on all vertices. Refine each color by the old color and the multiset of pairs consisting of adjacency and vertex color over all vertices. Iterate until the partition stabilizes. Every automorphism fixing all initially distinguished vertices preserves each class by induction. Number vertices from zero as in the published decimal data.

* The first run gives class sizes 3, 4, 10, 15 and 20. Vertex 15 lies in the class of size 20.
* Starting again with vertex 15 distinguished gives the class \(\{0,10\}\) for vertex 0.
* Starting with vertices 15 and 0 in two distinct distinguished colors gives singleton classes only.

By orbit-stabilizer the automorphism group has order at most \(20\cdot2\cdot1=40\), giving equality. The first five color classes need not coincide with the seven vertex orbits.

List the group elements lexicographically by their image tuples, beginning with index zero. The elements \(a,b,z\) at indices \(5,3,8\) have orders \(5,4,2\). They satisfy \(b a b^{-1}=a^2\), and \(\langle a,b\rangle\) has order 20. This is the affine group over the field of five elements, with \(a\) corresponding to translation by 1 and \(b\) to multiplication by 2. The element \(z\) lies outside this subgroup and centralizes it, proving the direct product.

Run [full_group.py](full_group.py) with Python 3.10+ after checking the root. The proof of the group order upper bound uses only the binary adjacency matrix.
