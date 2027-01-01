# Local run on 2027-01-01

All computations were deterministic and CPU-only. The local checkout of
[beatarxiv](https://github.com/beatarxiv/beatarxiv/tree/c16b7217db12605cf99a47e90eb01ac972947a61)
was at commit c16b7217db12605cf99a47e90eb01ac972947a61. Git reported no
changes to the two benchmark directories. The replay used their original
verify.py scripts. The checkers accepted both witnesses and rejected both
strict improvement claims. The known planar threshold for 10 holes is 45
and that for 26 holes is 101, one cell above each target.

## Scope of the finite comparisons

* For d from 2 through 6 and h from 1 through 80, enumerate rainbow label sets
  by binary incidence rank, compare the complete prefix, then compute all
  coordinate projections directly. Compare the weighted sum for (r,s) equal
  to (1,1), (2,3), and (4,1).
* Minimize each projection sum independently over every nonempty subset of
  grids of sizes 4 by 3, 3 by 2 by 2 and 2 by 2 by 2 by 2. These searches
  cover 4095, 4095 and 65535 families respectively.
* Enumerate all 32767 nonempty solid masks on the 5 by 3 grid and all 65535
  on the 4 by 4 grid. Keep connected masks and score planar unit deep holes
  by an independent bit-board flood. The first grid gives minima of 8 and
  13 cells for at least one and at least two holes. The second grid admits
  one deep hole with minimum area 8 and never two.
* For a solid square frame of thickness 2 with a 3 by 3 core and a solid
  cubic frame of thickness 1 with a 2 by 2 by 2 core, enumerate all 511 and
  255 nonempty choices of missing core cells. Check disconnected cases and
  compare hole and depth counts with explicit pairwise distances.
* Test 180 constructed solids across dimensions 2 through 5, all four
  stored examples, noncubical and shallow holes, invalid inputs, perfect
  powers and very large integers. The six-dimensional decimal output below
  is a regression value. Independent large-integer checks use the planar
  closed form and complete blocks.

These are bounded comparisons. They cannot certify an unrestricted lower
bound or establish priority.

## Script and example fingerprints (SHA-256)

~~~text
a0c37bca8ebd80317ed2499479a0650831e1331eecea4b7276b77f6c2b54c319  deep_holes.py
e70ecafb8710b6451048266f4b972f273bd206a4c054ed91b9612286eb91a41a  examples/d3-h13-r2-s3.json
1e425ac047dabe2e675e80826bf99047992fcd05285ed23196182623205ad101  examples/n100.json
58e560488e73b7af53807c5f6493dfa64ef5816817ee3c75b5d075256cb7d423  examples/n44.json
1500872a7c99fc07bafd80a012e110f02805d43a905b805bf0fd4b30b6702ed3  examples/one.json
3c7e22ac8525308ebd8361f86a690d6a888108099b49640015ddd7e069c40109  replay.py
49d34de9df8b2297b6efe3672b7ff8620d3f09e9af5c357da74b7363ff519db8  test_deep_holes.py
~~~

## Reproduction transcript

The replay prints the basenames of its command arguments. It passes absolute
paths to the original scripts and the stored witnesses. Exit 1 is expected
only for the two strict improvement checks.

~~~text
$ python -BS test_deep_holes.py
test_all_planar_solids (__main__.Checks) ... ok
test_all_projected_subsets (__main__.Checks) ... ok
test_colex_and_projection_formula (__main__.Checks) ... ok
test_examples (__main__.Checks) ... ok
test_framed_grids (__main__.Checks) ... ok
test_geometry (__main__.Checks) ... ok
test_large_values_and_boundaries (__main__.Checks) ... ok
test_negative_controls (__main__.Checks) ... ok
test_other_components_and_irregular_holes (__main__.Checks) ... ok

----------------------------------------------------------------------
Ran 9 tests in 1.515s

OK

$ python -IBS deep_holes.py count 3 13 2 3 --projections
{"formula": 2342, "P": [1, 8, 18, 13]}

$ python -IBS deep_holes.py count 6 123456789012345678901234567890 7 11 --projections
{"formula": 3980467580059913891113542356179298245, "P": [1, 423387, 74690192605, 7027294999277959, 371907695506294906099, 10497375797176235315735259, 123456789012345678901234567890]}

$ python -IBS deep_holes.py count 2 10 1 1 --projections
{"formula": 45, "P": [1, 7, 10]}

$ python -IBS deep_holes.py count 2 26 1 1 --projections
{"formula": 101, "P": [1, 11, 26]}

$ python -IBS deep_holes.py check 2 1 1 1 examples/one.json --boxes-only
{"area": 8, "connected": true, "holes": 1, "deep": 1, "eligible": 1, "exact_deep_boxes": 1, "formula": 8, "surplus": 0}

$ python -IBS deep_holes.py check 3 13 2 3 examples/d3-h13-r2-s3.json --boxes-only
{"area": 2342, "connected": true, "holes": 13, "deep": 13, "eligible": 13, "exact_deep_boxes": 13, "formula": 2342, "surplus": 0}

$ python -IBS deep_holes.py check 2 9 1 1 examples/n44.json --area 44 --boxes-only
{"area": 44, "connected": true, "holes": 9, "deep": 9, "eligible": 9, "exact_deep_boxes": 9, "formula": 40, "surplus": 4}

$ python -IBS deep_holes.py check 2 25 1 1 examples/n100.json --area 100 --boxes-only
{"area": 100, "connected": true, "holes": 25, "deep": 25, "eligible": 25, "exact_deep_boxes": 25, "formula": 96, "surplus": 4}

$ python -IBS replay.py ../../../data/repo
Python 3.10.11 on Windows AMD64

papers/polyomino-deep-holes-n44/verify.py SHA256 5f3712bbeccec573cec943050f3112585149e3c0271a2c5dd2b936ee196b731c
examples/n44.json SHA256 58e560488e73b7af53807c5f6493dfa64ef5816817ee3c75b5d075256cb7d423
python -I -O -B verify.py --self-test
exit 0 OK: baseline 9; negative controls rejected.
python -I -O -B verify.py n44.json
exit 0 {"verified": true, "metric_value": 9}
python -I -O -B verify.py --require-improvement n44.json
exit 1 ERROR: valid witness (9) does not improve the pinned baseline

papers/polyomino-deep-holes-n100/verify.py SHA256 e3e9b716dee362a2b4f179fb3a3f85179942be264a90a984d09b6a826db9c4a5
examples/n100.json SHA256 1e425ac047dabe2e675e80826bf99047992fcd05285ed23196182623205ad101
python -I -O -B verify.py --self-test
exit 0 OK: baseline 25; negative controls rejected.
python -I -O -B verify.py n100.json
exit 0 {"verified": true, "metric_value": 25}
python -I -O -B verify.py --require-improvement n100.json
exit 1 ERROR: valid witness (25) does not improve the pinned baseline

Both witnesses tie the pinned baselines.
~~~
