; The race's rules, the status bar, the course map (fsub2/src/hud.asm).  To be ported.

.segment "GAME"

.proc RaceRules
    rts
.endproc


; (until the modules are in: what a race's start calls)
.proc RaceInit
    jsr InitCar
    jsr InitRivals
    jmp SceneInit
.endproc
