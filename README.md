# fsub

F-Zero style racers for the Game Boy.

| Folder | What | Play |
|---|---|---|
| `fsub1/` | fsub: the original Game Boy game, the road drawn with per-line scrolling (straights and bends) | [fireflyk64.github.io/fsub](https://fireflyk64.github.io/fsub/) |
| `fsub2/` | fsub2: the Game Boy Color sequel with real corners at 60 Hz (precomputed road pictures, 8 MB ROM) | [fireflyk64.github.io/fsub2](https://fireflyk64.github.io/fsub2/) |
| `makingfsub/` | the write-up, "Making fsub" | [fireflyk64.github.io/makingfsub](https://fireflyk64.github.io/makingfsub/) |
| `makingfsub2/` | an unpublished draft about the first fsub2 | |

Each game builds with `make` in its own folder (rgbds, python3) and publishes with its own
`./deploy-web.sh` to the Pages repo beside this one (`../fireflyk64.github.io`).

The first fsub2, a 30 Hz renderer that fsub2 replaced, is at the git tag `fsub2-30hz`
(its ROMs are still on the fsub2 page as `?build=old` and the like).
