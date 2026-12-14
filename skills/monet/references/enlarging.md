# Enlarging for print

```
monet enlarge --image pond --version v7 --size 4K
monet enlarge --file "poster.jpg" --image poster --size 4K
```

The first form enlarges a version, the second any picture. 4K costs about 12 cents, 8K about 34. Both need a yes. 8K needs a 2K picture to start from.

**Enlarging comes last, and once.** Afterwards only single areas can be edited. If the user still plans changes to the whole picture, say so before enlarging. To get 8K later, enlarge the 2K version again, not the 4K one.

The model redraws fine detail. Open both pictures and compare faces, lettering, railings and leaves.

## Which size is enough

Long side in pixels:

| Proportion | 2K | 4K | 8K |
|---|---|---|---|
| 1:1 | 2048 | 4096 | 8192 |
| 4:5, 5:4 | 2272 | 4544 | 9088 |
| 3:4, 4:3 | 2336 | 4672 | 9344 |
| 2:3, 3:2 | 2496 | 4992 | 9984 |
| 16:9, 9:16 | 2720 | 5440 | 10880 |
| 21:9 | 3061 | 6122 | 12244 |

Needed for paper:

| Paper | 150 dpi, seen from 1 m or more | 300 dpi, held in the hand |
|---|---|---|
| A4 | 1754 | 3508 |
| A3 | 2480 | 4961 |
| A2 | 3508 | 7016 |
| A1 | 4967 | 9933 |
| A0 | 7022 | 14043 |

4K is enough for A3 in a booklet and for an A1 poster on a wall. A0 needs 8K. If a size falls short by less than a tenth, nobody will see it.
