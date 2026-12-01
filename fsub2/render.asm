; fsub2's road: the course's true shape, seen from behind the car.
;
; The picture in VRAM holds a road of every width (narrow at the horizon, wide at the bottom),
; and every screen line can show any line of it (the line interrupt writes SCY as well as
; SCX).  So each frame:
;   1. the course is walked from just behind the car, 64 units at a time, in camera space (the
;      camera PLAYER_Z behind the car, looking where the car points): a vertex where a corner
;      starts or ends and every 64 units through one, up to ZFAR ahead;
;   2. each vertex's left and right road edge is projected (x = 80 + 160 u / z, line = 39 +
;      16640 / z: gen_gfx.py's ground), and the road between one vertex and the next, a quad,
;      is drawn into the spans: for every line its edges cross, the leftmost and rightmost x;
;   3. past the last vertex the road runs on to its vanishing point on the horizon;
;   4. every line then shows the picture's line whose road is as wide as its span (SCY), slid
;      to where the span is (SCX).
; Quads go near to far.  A line takes the first quad to reach it, and the quads that follow
; on from that one; a stretch of road further on that only runs beside it (across a hairpin)
; is not drawn there.
;
; tools/render_ref.py is this, integer for integer, in Python; tools/gen_render.py makes the
; tables.  Units: angles 65536 a turn; camera space 13.3 (u across, z ahead); screen x 13.3
; pixels, y 8.8 lines.

DEF RENDER_BANK EQU 11
DEF R_TOP       EQU SKY_END         ; ground lines on screen (above: the far city)
DEF R_BOTTOM    EQU HUD_LINE - 1
DEF SPAN_L      EQU $CC             ; per line (index = line): the span's left x, 0..160
DEF SPAN_R      EQU $CD             ; ...its right x
DEF SPAN_T      EQU $CE             ; ...the quad that last reached it (0: none)
DEF R_ZN        EQU R_ZNEAR * 8
DEF R_ZF        EQU R_ZFAR * 8
DEF R_UM        EQU R_UMAX * 8
; (R_LOD1, R_LOD2: past these ahead, corners in steps of 128 units, then a chunk at a time;
; R_MAXV vertices at most: gen_render.py)

DEF R_MONO      EQU 14564           ; 80 degrees: a road turned less than this off the view
                                    ; only runs away from it (see Render)
DEF V_U  EQU 0                      ; a vertex (wVerts, 32 bytes each): the centre line point,
DEF V_Z  EQU 2                      ; the heading there, its edge points in camera space and
DEF V_A  EQU 4                      ; on screen
DEF V_LU EQU 6
DEF V_LZ EQU 8
DEF V_RU EQU 10
DEF V_RZ EQU 12
DEF V_LX EQU 14
DEF V_LY EQU 16
DEF V_RX EQU 18
DEF V_RY EQU 20
DEF V_LB EQU 22                     ; (1: that edge point is behind the near plane)
DEF V_RB EQU 26
DEF V_SIZE EQU 32
DEF R_DEADLINE  EQU 118             ; Render's work ends by this line at the latest (the sprites
                                    ; still to be placed and the frame handed over before VBlank:
                                    ; wRDeadline, SpriteTime); it carries on after the frame is
                                    ; handed over (RenderLate)
DEF R_LATE      EQU 146             ; ...until this one (a little into VBlank: the next frame
                                    ; starts that much later), and on in the next frame
DEF R_CADENCE   EQU 2               ; a new picture is shown this many frames after the last at
                                    ; the soonest: an even 30 a second, not 30 to 60 by turns
DEF R_MINV      EQU 4 - FARON               ; vertices a picture has (if the road goes that far), time or
                                    ; not; past that, each only if there is time (TimeForVertex):
DEF R_INFRONT   EQU 5               ; ...and up to this many while the last has an edge point behind the
                                    ; near plane (see .walk)
DEF R_RISE      EQU 12              ; (see .walk: about half a second of pictures with time to spare)
DEF R_V_STEP    EQU 12              ; ...lines of the screen its step of the walk takes,
DEF R_V_EDGES   EQU 22              ; ...each vertex's edges,
DEF R_V_FIXED   EQU 78 + 38 * FARON              ; ...and the road's set-up and Finalize
DEF R_V_FRAME   EQU 18              ; ...and what a frame's own work takes before the road's
DEF R_HOLD_DEADLINE EQU 136         ; Render's deadline in a frame that shows nothing new (the
                                    ; sound and the status bar after it; RenderLate on to R_LATE)
DEF ROAD_STAMP  EQU 200             ; (a line buffer's SCX page: the picture of the road it has)
; What a piece of work may take, in lines (a ground line leaves the main loop about 150 cycles):
; nothing is started that would not end by the deadline.
DEF R_FINALIZE  EQU 40              ; Finalize
DEF R_T_START   EQU 22              ; a picture's start: Setup, its first vertex
DEF R_T_STEP    EQU 12              ; a step of the walk, and a vertex
DEF R_T_FAR     EQU 20              ; the walk's far vertex (FarOn)
DEF R_T_INIT    EQU 5               ; RoadInit
DEF R_T_UNIT    EQU 8               ; an edge's setting up (clipping too); its lines are timed
                                    ; as they go (TimeLines)
DEF R_SAMPLES   EQU 15              ; samples of the course at most (8 bytes each: along, u, z,
DEF S_DS EQU 0                      ; the heading on to the next), in the parts of wRoadScx's
DEF S_U  EQU 2                      ; and wRoadScy's pages that are not lines
DEF S_Z  EQU 4
DEF S_A  EQU 6
DEF SAMPLES0    EQU $D600 + R_BOTTOM + 1
DEF SAMPLES1    EQU $D700 + R_BOTTOM + 1
    ASSERT LOW(SAMPLES0) + R_SAMPLES * 8 <= 256

SECTION "span l", WRAM0[SPAN_L * 256 + R_TOP]
    ds R_BOTTOM - R_TOP + 1
SECTION "span r", WRAM0[SPAN_R * 256 + R_TOP]
    ds R_BOTTOM - R_TOP + 1
SECTION "span t", WRAM0[SPAN_T * 256 + R_TOP]
    ds R_BOTTOM - R_TOP + 1

SECTION "render vars", WRAM0[SPAN_L * 256 + R_BOTTOM + 1]
wRSdS:   ds 2       ; the walk: how far along the road from the car (units)
wRPU:    ds 2       ; ...the current point on the centre line
wRPZ:    ds 2
wRPhi:   ds 2       ; ...the heading there
wRSP:    ds 2       ; ...the next sample's place
wRK:     db         ; ...the sub-segment (64 units) it starts, mod 256
wRL:     db         ; ...that sub-segment's bend (angle / 256 a step)
wRQ:     db         ; quad being drawn (1 on)
wRNV:    db         ; vertices so far
wRFar:   db         ; the walk has gone far enough
wRCoarse: db        ; (FarOn: Advance takes the biggest step there is, up to this many sub-segments)
wRTurned: db        ; (FarOn: how far its steps have turned)
wRChord: db         ; the edge being walked is a quad's end (skipped if under two lines)
wRStep:  db         ; sub-segments in this step (1, 2 or 4: fewer vertices far off)
wRPre:   db         ; how many vertices from the first form a road that only runs away: each
                    ; one's edge points higher up the screen than the last's (behind counts
                    ; as below it)
wRStage: db         ; (RoadUnit) 0 its left edge, 1 its right edge, 2 tags, 3 the rest by quads
wRQBase: db         ; (the first quad's vertex)
wRMode:  db         ; how an edge's lines are taken: 0 quads and tags, 1 left x, 2 right x
wRPhase: db         ; Render's place: 0 start, 1 walk, 2 road set-up, 3 road, 4 lines, 5 the walk's far vertex
wRUnit:  db         ; ...the vertex or quad it has got to
wRSub:   db         ; ...the edge of it
wRLine:  db         ; ...the line Finalize has got to, and where this call of it stops
wRLineEnd: db
wRoadGen: db        ; pictures of the road finished
wRFinPage: db       ; the line buffer (SCX page) Finalize puts one into
wRBusy:  db         ; (tools) Render is running
wRDeadline: db      ; the line Render's work ends by this frame (the main loop sets it)
wSpriteLines: db    ; what showing a picture took lately, in lines (SpriteTime)
wRLate:  db         ; Render is running after the frame was handed over (the deadline R_LATE)
wRAbort: db         ; an edge would not fit before the deadline: its unit is put off
wRKeep:  ds 5       ; (RoadUnit: wRUnit, wRSub, wRMode, wRStage, wRQ as they were)
wRResume: db        ; a quick walk was stopped part way: on from wRResLine, x wRResX
wRResLine: db
wRResX:  ds 2
wRResXH: db         ; (the slow walk's x has a third byte)
wESide:  db         ; (the slow walk: off the screen to one side all the way, that side's x + 1)
; The course near the car, for placing sprites (ProjectOnRoad): a sample at every step of the
; walk (where it is along the road from the car, in camera space, the heading on to the next),
; for the picture being made and for the one on screen.
wRSCar:  ds 2       ; the car's place along the race (units), for the picture being made
wRShownSCar: ds 2   ; ...and for the one on screen
wRNS:    db         ; samples so far
wRShownNS: db       ; ...in the picture on screen
wRShown: db         ; which sample buffer that is (0, 1)
wPOX:    db         ; (ProjectOnRoad) across the road
wPOS:    db         ; ...64 sin, 64 cos of the heading on from its sample (x's sign on them);
wPOC:    db         ; then k - 2 (z = m 2^k)
wPOT:    db         ; ...its line's depth d
wELy:    ds 2       ; (WalkScreen) log2 of the edge's height
wELs:    ds 2       ; ...log2 of its slope (less 12): width over height
wENeg:   db         ; ...it runs leftward down the screen
wRT4:    db         ; (Setup) quarter units into the car's sub-segment
wMA:     db         ; (multiplies)
wMD:     db
wMLo:    db
wPM:     db         ; (Project)
wPK:     db
wPX:     ds 2
wPY:     ds 2

SECTION "render vars 2", WRAM0[SPAN_R * 256 + R_BOTTOM + 1]
wCA:     ds 4       ; (Clip) the point behind, the point in front
wCB:     ds 4
wEX0:    ds 2       ; (WalkScreen) an edge on screen
wEY0:    ds 2
wEX1:    ds 2
wEY1:    ds 2
wEFirst: db
wELast:  db
wESlope: ds 3       ; 16.8 pixels a line
wEX:     ds 3       ; 16.8: x on the line being visited
wProd:   ds 4       ; (MulS16x16)
wMulSign: db

; Showing pictures (the main loop's side: fzero.asm ShowPicture).  A finished picture goes
; straight into the back line buffer, if that is free, and waits there (wRHeld) until it may be
; shown: R_CADENCE frames after the last.  Frames in between hold the picture on screen and do
; nothing for it, so the road has all of them.  What the picture is of (the car's place, the
; sky's turn) goes with it, so that the ground's stripes, the sky and the sprites drawn with it
; are of the same moment.
SECTION "render show", WRAM0
wRHeld:      db     ; a finished picture is in the back buffer, waiting to be shown
wRLastShow:  db     ; the frame (hFrame) at whose end the last was shown
wRSprDeadline: db   ; Render's deadline in a frame that may show one (SpriteTime)
wRShowNow:   db     ; this frame may show one: Render returns as soon as it has finished one
wSprDecay:   db     ; (SpriteTime: shows till what showing takes falls back a line)
wRPicPos:    ds 3   ; the picture being made: hPos when it was begun
wRPicCoarse: db     ; ...hPosCoarse
wRPicSky:    db     ; ...hSkyX's whole part
wRShowPos:   ds 3   ; the last finished picture's (the one held, or on screen)
wRShowCoarse: db
wRShowSky:   db
wRShowX:     ds 2   ; ...its hX and its facing (LateTurn)
wRShowFacing: ds 2
; The moment a picture is of: the car as it was two frames before the picture goes up, always,
; so that every picture moves on by as much as the time it follows the last by (PickMoment).
; The car's last four frames are kept for that (RecordMoment, by hFrame & 3).
DEF M_POS    EQU 0  ; hPos (3)
DEF M_SKY    EQU 3  ; hSkyX's whole part
DEF M_X      EQU 4  ; hX
DEF M_FACING EQU 6  ; wFacing
DEF M_SIZE   EQU 8
wRMom:       ds M_SIZE  ; the picture being made
wOwed:       db     ; make PHYS=30: frames the car has yet to be driven for (fzero.asm MainLoop)
wRSpec:      db     ; ...is of the frame after the one it was begun in, guessed: RecordMoment
                    ; checks the guess when that frame comes, and has it begun again if it is out
wRSpecN:     db     ; (tools: guesses made, guesses out)
wRSpecBad:   db
wRTrimN:     db     ; (tools: walks ended at the cap; of them where the road could not run on;
wRCutN:      db     ; times the cap came down)
wRFallN:     db
wRRunOn:     db     ; the last vertex of the picture being made is its run on (FarOn)
wRCap:       db     ; vertices a picture has at most, by the time pictures have had lately
wRRise:      db     ; ...pictures running that had time for more
wRRiseNeed:  db     ; ...how many of those it takes for the cap to go up one
wRSinceRise: db     ; ...pictures at the cap since it last went up (255: many)
SECTION "moment history", WRAM0, ALIGN[5]
wHist:       ds 4 * M_SIZE

; Render's own work RAM: bank 2 of WRAMX, switched in while it runs.  Bank 2 has its own copies
; of what interrupts and the multiplies read from bank 1 (wPalPages, the quarter squares), so
; nothing notices the switch.
SECTION "render verts", WRAMX[$D400], BANK[2]
wVerts:  ds (R_MAXV + 1) * V_SIZE    ; (and one for the road's run on: FarOn)
SECTION "render result", WRAMX[$D600], BANK[2]
wRoadScx: ds 256    ; the last finished picture: each ground line's SCX
wRoadScy: ds 256    ; ...and SCY

; ---------------------------------------------------------------------------------------------
; The steering shows two frames sooner than the picture could: a picture is of the car two
; frames back (PickMoment), and as it goes up its lines are slid by what the car has turned and
; moved across since.  A turn slides the far road most and the road under the car not at all
; (the car turns where it is: its line is LT_PIVOT down from the horizon); a move across slides
; the near road most.  So line d down from the horizon is slid by A - d * step pixels:
; A = 5.24 a step of the turn (as the sky), step = A / 93 - the move / 102.  Small turns and
; moves only (two frames' worth): it is the true picture to within a pixel or so (tools:
; warp.py against render_ref.py).  After BuildLines, before the sprites: they follow the lines.
DEF LT_TURN_MAX EQU 3 * 256         ; the turn made up for at most (steps, 8.8)
DEF LT_SIDE_MAX EQU 8 * 256         ; ...and the move across (pixels, 8.8)
SECTION "late turn", ROM0
LateTurn:
    ld hl, wRShowFacing
    ld a, [wFacing]
    sub [hl]
    ld e, a
    inc hl
    ld a, [wFacing + 1]
    sbc [hl]
    ld h, a
    ld l, e
    ld bc, LT_TURN_MAX
    call .clamp
    ld d, h
    ld e, l                     ; A = 5 1/4 the turn (8.8 pixels)
    add hl, hl
    add hl, hl
    add hl, de
    sra d
    rr e
    sra d
    rr e
    add hl, de
    push hl
    sra h                       ; 11 (A / 4)
    rr l
    sra h
    rr l
    ld d, h
    ld e, l
    add hl, hl
    add hl, hl
    add hl, hl
    add hl, de
    add hl, de
    add hl, de
IF SHORT                        ; (12: the car, and so the line that does not slide, is 8 higher)
    add hl, de
ENDC
    push hl
    ld hl, wRShowX
    ldh a, [hX]
    sub [hl]
    ld e, a
    inc hl
    ldh a, [hX + 1]
    sbc [hl]
    ld h, a
    ld l, e
    ld bc, LT_SIDE_MAX
    call .clamp
    sra h                       ; 10 (the move / 4)
    rr l
    sra h
    rr l
    ld d, h
    ld e, l
    add hl, hl
    add hl, hl
    add hl, de
    add hl, hl
    ld d, h
    ld e, l
    pop hl
    ld a, l                     ; step = (11 A / 4 - 10 move / 4) / 256, 8.8 pixels a line
    sub e
    ld a, h
    sbc d
    ld c, a
    add a
    sbc a
    ld b, a                     ; bc = step
    pop hl                      ; A
    ld a, h
    or l
    or c
    ret z                       ; (no turn, no move: as it is)
    push hl
    ld h, b                     ; the first ground line's: A - (R_TOP - HORIZON + 1) step, + 1/2
    ld l, c
    ld d, h
    ld e, l
    add hl, hl
    add hl, hl
    add hl, hl
    add hl, de                  ; 9 step
    ASSERT R_TOP - HORIZON + 1 == 9
    ld d, h
    ld e, l
    pop hl
    ld a, l
    sub e
    ld l, a
    ld a, h
    sbc d
    ld h, a
    ld de, 128
    add hl, de
    ld d, h
    ld e, l                     ; de = this line's slide
    ldh a, [hBuiltScx]
    ld h, a
    ld l, R_TOP
    ASSERT (R_BOTTOM + 1 - R_TOP) % 8 == 0
.rows
    REPT 8
        ld a, [hl]
        add d
        ld [hl], a
        inc l
        ld a, e
        sub c
        ld e, a
        ld a, d
        sbc b
        ld d, a
    ENDR
    ld a, l
    cp R_BOTTOM + 1
    jr nz, .rows
    ret
.clamp                          ; hl (signed) no further from 0 than bc
    bit 7, h
    jr nz, .negative
    ld a, l
    sub c
    ld a, h
    sbc b
    ret c
    ld h, b
    ld l, c
    ret
.negative
    push hl
    add hl, bc
    bit 7, h
    pop hl
    ret z
    xor a
    sub c
    ld l, a
    sbc a
    sub b
    ld h, a
    ret

; (In ROM0: it needs none of the render bank's tables, and that bank is full.)
SECTION "pick moment", ROM0
; The moment the picture now beginning is of, into wRMom: the car as it is, was or will be two
; frames before the picture is due up (R_CADENCE after the last one shown, or after the one
; waiting to be).  Begun in that frame: the car now.  Begun later (the last picture took long):
; the car a frame ago.  Begun a frame sooner (the last one was quick): the car a frame on, guessed
; from how it moved this frame, and checked when that frame comes (RecordMoment).  Sooner still:
; carry, not yet.
PickMoment:
    ld a, [wRLastShow]
    add R_CADENCE
    ld b, a
    ld a, [wRHeld]
    or a
    jr z, .target
    ld a, b
    add R_CADENCE
    ld b, a
.target
    ldh a, [hFrame]
    ld c, a
    ld a, b
    sub c
    sub 2                       ; frames from now to the moment
    jr z, .copy
    bit 7, a
    jr nz, .past
    dec a
    jr z, .guess
    scf
    ret
.past
    dec c
.copy
    ld a, c                     ; wRMom = frame c's
    call HistAt
    ld de, wRMom
    ld b, M_SIZE
.copyByte
    ld a, [hl+]
    ld [de], a
    inc de
    dec b
    jr nz, .copyByte
    and a
    ret
.guess                          ; this frame's + (this frame's - the last frame's), each part
IF PHYS != 60                   ; (make PHYS=30: the car is driven every other frame, so the
    ld a, [wOwed]               ; frame after one it was driven on is the same, and the frame
    or a                        ; after one it was not is a step on: as far again as the last
    jr z, .copy                 ; step took it)
ENDC
    ld a, c
    call HistAt
    ld d, h
    ld e, l                     ; de -> this frame's
    ld a, c
    dec a
IF PHYS != 60
    dec a
ENDC
    call HistAt                 ; hl -> the last frame's
    ld a, [de]                  ; hPos: it moves less than 256 units a frame
    sub [hl]
    ld c, a
    inc de
    inc hl
    ld a, [de]
    sbc [hl]
    ld b, a                     ; bc = how far it moved
    dec de
    add a
    sbc a
    ld [wRMom + M_POS + 2], a   ; (its sign, for the third byte)
    ld a, [de]
    add c
    ld [wRMom + M_POS], a
    inc de
    ld a, [de]
    adc b
    ld [wRMom + M_POS + 1], a
    inc de
    ld a, [de]
    ld c, a
    ld a, [wRMom + M_POS + 2]
    adc c
    ld [wRMom + M_POS + 2], a
    inc de
    inc hl
    inc hl
    ld a, [de]                  ; the sky
    sub [hl]
    ld c, a
    ld a, [de]
    add c
    ld [wRMom + M_SKY], a
    inc de
    inc hl
    FOR N, M_X, M_SIZE, 2       ; hX, the facing
        ld a, [de]
        sub [hl]
        ld c, a
        inc de
        inc hl
        ld a, [de]
        sbc [hl]
        ld b, a
        dec de
        ld a, [de]
        add c
        ld [wRMom + N], a
        inc de
        ld a, [de]
        adc b
        ld [wRMom + N + 1], a
        inc de
        inc hl
    ENDR
    ld a, 1
    ld [wRSpec], a
    ld hl, wRSpecN
    inc [hl]
    and a
    ret

; a = a frame (hFrame) -> hl -> its entry of wHist
HistAt:
    and 3
    add a
    add a
    add a
    add LOW(wHist)
    ld l, a
    ld h, HIGH(wHist)
    ret

; ---------------------------------------------------------------------------------------------
SECTION "render", ROMX, BANK[RENDER_BANK]

; A picture of the road: each ground line's SCX and SCY, into wRoadScx and wRoadScy (then
; RenderCopy puts them into the line buffers).  It takes as long as it takes: called once a
; frame, it works on until R_DEADLINE and goes on from there next frame, so on a straight the
; road is new every frame, and seen side on through a corner every second or third.
;
; Two ways to draw.  Mostly the road ahead only runs away from the camera (no vertex is turned
; 80 degrees or more off the view): then each of its edges crosses every line once, and a line's
; span is just where its left edge crosses it to where its right edge does.  Otherwise (a
; hairpin, a corner seen side on) quads are drawn near to far, a line taking the first to reach
; it and the ones after that join on (wRQ, the tags).
; The time left after the frame is handed over, until R_LATE (or VBlank, whichever first).
RenderLate:
    ld a, 1
    ld [wRLate], a
    call Render
    xor a
    ld [wRLate], a
    ret

Render:
    ld a, 2
    ldh [rSVBK], a
    ld [wRBusy], a              ; (tools: Render is running)
    ld a, [wRPhase]
    or a
    jr z, .start
    dec a
    jr z, .walk
    dec a
    jp z, .roadInit
    dec a
    jp z, .road
    dec a
    jp z, .lines
    jp .farOnDue
.start                          ; the course, walked into wVerts (with this frame's car)
    ld b, R_T_START
    call DeadlineIn
    jp c, .yield
    call PickMoment
    jp c, .yield                ; (too soon)
    call Setup
    xor a
    ld [wRNS], a
    call SampleBuf
    ld a, l
    ld [wRSP], a
    ld a, h
    ld [wRSP + 1], a
    call Sample
    xor a
    ld [wRNV], a
    ld [wRFar], a
    ld [wRCoarse], a
    ld [wRPre], a
    inc a
    ld [wRPhase], a
    call EmitV
.walk
    ld b, R_T_STEP
    call DeadlineIn
    jp c, .yield
    call Advance
    jr z, .walk
    call EmitV
    ld a, [wRFar]
    or a
    jp nz, .walked
    ld a, [wRNV]
    cp R_MAXV
    jp nc, .walked
    cp R_INFRONT                ; (up to R_INFRONT vertices: not all the way round a road that
    jr nc, .ahead               ; runs back past the camera)
    dec a                       ; An edge point of this vertex still behind the near plane: on to
    ld l, a                     ; the next, whatever the time.  (A road cannot end there: that
    ld h, 0                     ; side of it has nowhere to run on from, and with one side there
    REPT 5                      ; is no road at all.  Seen with three vertices, the car turned
        add hl, hl              ; well across the road: a picture with no road in it.)
    ENDR
    ASSERT V_SIZE == 32
    ld de, wVerts + V_LB
    add hl, de
    ld a, [hl]
    ld de, V_RB - V_LB
    add hl, de
    or [hl]
    jp nz, .walk
.ahead
    ld a, [wRNV]
    cp R_MINV                   ; past R_MINV, another only up to wRCap, the number the pictures
    jr c, .detail               ; have had time for lately.  So how far the road is drawn is
    ld hl, wRCap                ; steady from picture to picture: it used to be whatever each
    cp [hl]                     ; picture's own time allowed, and the far road came and went
    jr c, .inCap                ; with every other picture.
    ld hl, wRSinceRise          ; At the cap.  (Pictures since it last went up, for .inCap)
    inc [hl]
    jr nz, .counted
    dec [hl]
.counted
    ld hl, wRNV                 ; Had there been time for two more?  wRRiseNeed such pictures
    inc [hl]                    ; running, and the cap goes up one.
    call TimeForVertex
    ld hl, wRNV
    dec [hl]
    ld hl, wRRise
    jr c, .noRise
    inc [hl]
    ld a, [wRRiseNeed]
    ld b, a
    ld a, [hl]
    cp b
    jr c, .capped
    ld a, [wRCap]
    cp R_MAXV
    jr nc, .noRise
    inc a
    ld [wRCap], a
    xor a
    ld [wRSinceRise], a
.noRise
    ld [hl], 0
.capped
    ld hl, wRTrimN
    inc [hl]
    call CanVanish
    jp nc, .walked
    ld hl, wRCutN
    inc [hl]
    jp .walked
.inCap
    call TimeForVertex          ; Under the cap, and no time even so: this picture stops here,
    jr nc, .timeFor             ; and the cap comes down one (not all the way: one picture short
    ld hl, wRCap                ; of time, begun late or begun again, is not the pictures to come)
    ld a, [wRNV]
    dec [hl]
    cp [hl]
    jr c, .fell
    ld [hl], a
.fell
    xor a
    ld [wRRise], a
    ld a, [wRSinceRise]         ; soon after it went up: it did not hold, so the wait for the
    cp R_RISE * 2               ; next rise is twice as long (up to 8 times); else the usual
    ld a, R_RISE
    jr nc, .needSet
    ld a, [wRRiseNeed]
    add a
    cp R_RISE * 8 + 1
    jr c, .needSet
    ld a, R_RISE * 8
.needSet
    ld [wRRiseNeed], a
    ld hl, wRFallN
    inc [hl]
    jp .walked
.timeFor
    ld a, [wRNV]
.detail
    ld hl, wRPre                ; (and R_AFTER past where the road stops running away: the far
    sub [hl]                    ; side of a corner seen side on soon covers few lines)
    cp R_AFTER
    jp c, .walk
.walked                         ; The walk's far vertex, a piece of work of its own (it may be
    ld a, 5                     ; put off to the next frame)
    ld [wRPhase], a
.farOnDue
    ld b, R_T_FAR
    call DeadlineIn
    jp c, .yield
    ; Where the walk stops short of the distance and the road is turned too far off the view to
    ; run on to a vanishing point, it used to just end there, and came and went as the car's
    ; angle crossed the limit.  One vertex more, straight on (RunOn; or with make FARON=1
    ; further along the course: FarOn), carries it on off the screen, or round and back in a
    ; hairpin.
    xor a
    ld [wRRunOn], a
    ld a, [wRFar]
    or a
    jr nz, .ranOn
    call CanVanish
IF !FARON
    jr nc, .ranOn
    call RunOn
ELSE
    jr c, .farOn
    ld a, [wRK]                 ; (it can run to its vanishing point: and is that where the
    call Level                  ; course goes?  Straight for this chunk and two more)
    or a
    jr nz, .farOn
    ld a, [wRK]
    add 4
    call Level
    or a
    jr nz, .farOn
    ld a, [wRK]
    add 8
    call Level
    or a
    jr z, .ranOn
.farOn
    call FarOn
ENDC
    ld a, 1
    ld [wRRunOn], a
.ranOn
    ld a, 2
    ld [wRPhase], a
.roadInit
    ld b, R_T_INIT
    call DeadlineIn
    jp c, .yield
    call RoadInit
    ld a, 3
    ld [wRPhase], a
.road                           ; the road, an edge at a time, into the spans
    ld b, R_T_UNIT
    call DeadlineIn
    jp c, .yield
    call RoadUnit
    jp c, .yield                ; (put off: it would not fit)
    jr nz, .road
    ld a, 4
    ld [wRPhase], a
    ld a, R_TOP
    ld [wRLine], a
.lines                          ; and the spans into lines, all at once, straight into the
    ld a, [wRHeld]              ; back buffer: once that is free (no picture waiting there, nor
    or a                        ; handed over and not yet on screen)
    jp nz, .yield
    ldh a, [hReady]
    or a
    jp nz, .yield
    ld a, [wRLate]              ; (after the frame's work, with nothing handed over: the back
    or a                        ; buffer is not needed before the next frame's, so on into
    jr nz, .backFree            ; VBlank if it takes that long)
    ld b, R_FINALIZE
    call DeadlineIn
    jp c, .yield
.backFree
    ldh a, [hFront]
    xor HIGH(wLinesA) ^ HIGH(wLinesB)
    inc a
    ld [wRFinPage], a
    call Finalize
.done                           ; (tools: a picture is finished here, into wRFinPage)
    ld hl, wRoadGen
    inc [hl]
    ld a, 1
    ld [wRHeld], a
    ld hl, wRPicPos             ; its moment, its samples and its car go with it
    ld de, wRShowPos
    REPT 5
        ld a, [hl+]
        ld [de], a
        inc de
    ENDR
    ld hl, wRMom + M_X
    ld de, wRShowX
    REPT 4
        ld a, [hl+]
        ld [de], a
        inc de
    ENDR
    ld a, [wRShown]
    xor 1
    ld [wRShown], a
    ld a, [wRNS]
    ld [wRShownNS], a
    ld a, [wRSCar]
    ld [wRShownSCar], a
    ld a, [wRSCar + 1]
    ld [wRShownSCar + 1], a
    xor a
    ld [wRPhase], a
    ld a, [wRShowNow]           ; (a frame that may show it: back to the main loop to do that
    or a                        ; now, while there is time; it calls again after)
    jp nz, .yield
    jp .start                   ; on with the next one, from this frame's car, if there is time
.yield
    ld a, 1
    ldh [rSVBK], a
    xor a
    ld [wRBusy], a
    ret

; Carry if there is no time for another vertex in the picture being made: its step of the walk,
; then every vertex's edges, the road's set-up and Finalize, before the deadline of the frame
; it is to be shown at the end of (R_CADENCE after the last shown, or after the one waiting to
; be).  Lines of the screen, from what the road's work has taken (gen notes: perf-notes.md).
TimeForVertex:
    ld a, [wRLastShow]
    add R_CADENCE
    ld b, a
    ld a, [wRHeld]
    or a
    jr z, .target
    ld a, b
    add R_CADENCE
    ld b, a
.target
    ldh a, [hFrame]
    ld c, a
    ld a, b
    sub c
    bit 7, a
    jr nz, .none                ; (late already)
    ld e, a                     ; frames from this one to that one
    ld hl, 0
    ld bc, 154 - R_V_FRAME      ; (each frame on the way has its own work first)
.frames
    ld a, e
    or a
    jr z, .counted
    add hl, bc
    dec e
    jr .frames
.counted
    ld a, [wRSprDeadline]       ; to its deadline
    ld c, a
    ld b, 0
    add hl, bc
    ldh a, [rLY]                ; from where this frame has got to
    ld c, a
    cp 144
    jr c, .now
    ld a, [wRLate]
    or a
    jr nz, .now
    ld a, c                     ; (VBlank, before this frame's work: its start)
    sub 154
    ld c, a
    ld b, $FF
    jr .left
.now
    ld b, 0
.left
    ld a, l
    sub c
    ld l, a
    ld a, h
    sbc b
    ld h, a                     ; hl = lines left
    bit 7, h
    jr nz, .none
    ld a, [wRNV]
    inc a
    ld e, a
    ld bc, R_V_FIXED + R_V_STEP
.need
    ld a, c
    add R_V_EDGES
    ld c, a
    jr nc, .noCarry
    inc b
.noCarry
    dec e
    jr nz, .need
    ld a, l                     ; lines left - lines needed: carry if short
    sub c
    ld a, h
    sbc b
    ret
.none
    scf
    ret

IF FARON
; Where the walk stopped short of the distance: one more vertex, a point of the course further
; on, reached in the biggest steps there are (to an even sub-segment, to a chunk, then a chunk
; at a time) with no vertices on the way: R_FAR_STEPS steps at most, turning no more than
; R_FAR_TURN in all (smaller steps when a bigger would), or until far enough.  So the far road is roughly where the course goes.  (It
; used to be straight on from where the walk stopped, and swung every time the next vertex
; came into the walk's reach.)  Its samples are kept, so things on that road are placed too.
DEF R_FAR_STEPS EQU 3
DEF R_FAR_TURN  EQU 32          ; (L x sub-segments: 45 degrees)
FarOn:
    xor a
    ld [wRTurned], a
    ld b, R_FAR_STEPS
.step
    push bc
    ld a, [wRK]                 ; the biggest step that turns it no further than R_FAR_TURN in
    call Level                  ; all (one quad cannot go further round than that): a chunk,
    ld c, a                     ; two sub-segments, one, or none
    ld a, [wRTurned]
    ld e, a
    ld d, 4
    ld a, c
    add a
    add a
    call .fits
    jr nc, .go
    ld d, 2
    ld a, c
    add a
    call .fits
    jr nc, .go
    ld d, 1
    ld a, c
    call .fits
    jr nc, .go
    pop bc
    jr .there
.go
    ld a, d
    ld [wRCoarse], a
    call Advance                ; (the biggest step from here that is no more than that)
    pop bc
    ld a, [wRL]                 ; how far it has turned: L x sub-segments (64: 90 degrees)
    ld c, a
    ld a, [wRStep]
    rra
    jr c, .turn
    sla c
    rra
    jr c, .turn
    sla c
.turn
    ld a, [wRTurned]
    add c
    ld [wRTurned], a
    ld a, [wRFar]
    or a
    jr nz, .there
    dec b
    jr nz, .step
.there
    xor a
    ld [wRCoarse], a
    ld a, [wRPre]               ; (never part of the road that only runs away, whose two sides
    push af                     ; are each just followed down the screen: this one may run
    call EmitV                  ; across it, and is drawn as a quad)
    pop af
    ld [wRPre], a
    ret
.fits                           ; a = a turn, e = the turn so far: carry if together over the limit
    add e
    bit 7, a
    jr z, .size
    cpl
    inc a
.size
    cp R_FAR_TURN + 1
    ccf
    ret

ELSE
; The walk's point R_RUN_ON units straight on along its heading, as one more vertex.
DEF R_RUN_ON EQU 512
RunOn:
    ld a, [wRPhi]
    ld l, a
    ld a, [wRPhi + 1]
    ld h, a
    ld de, RSin64
    call TabPair                ; bc = 64 sin, de = 64 cos (13.3)
    push de
    ld h, b
    ld l, c
    REPT 3                      ; x 8
        add hl, hl
    ENDR
    ASSERT R_RUN_ON == 64 * 8
    ld de, wRPU
    call AddToVar
    pop hl
    REPT 3
        add hl, hl
    ENDR
    ld de, wRPZ
    call AddToVar
    ld a, [wRPre]               ; (never part of the road that only runs away, whose two sides
    push af                     ; are each just followed down the screen: this one may run
    call EmitV                  ; across it, and is drawn as a quad)
    pop af
    ld [wRPre], a
    ret

ENDC

; No carry if the road can run on from the last vertex to a vanishing point on the horizon (as
; Vanish has it: the vertex in front, its heading within 70 degrees of the view).
CanVanish:
    ld a, [wRNV]
    dec a
    call VertexA
    inc hl
    inc hl
    ld a, [hl+]
    ld c, a
    ld a, [hl+]
    ld b, a                     ; z
    ld a, [hl+]
    ld e, a
    ld d, [hl]                  ; the heading
    bit 7, b
    jr nz, .no
    ld a, c
    sub LOW(R_ZN)
    ld a, b
    sbc HIGH(R_ZN)
    ret c
    ld h, d
    ld l, e
    call AngOff                 ; (RTan has the first and the last R_TAN_N entries: two bytes each)
    ld a, c
    sub LOW(R_TAN_N * 2)
    ld a, b
    sbc HIGH(R_TAN_N * 2)
    jr c, .yes
    ld a, c
    sub LOW(2048 - R_TAN_N * 2)
    ld a, b
    sbc HIGH(2048 - R_TAN_N * 2)
    ret                         ; (carry: between, no)
.yes
    and a
    ret
.no
    scf
    ret

; hl -> the sample buffer being made
SampleBuf:
    ld hl, SAMPLES1
    ld a, [wRShown]
    or a
    ret z
    ld hl, SAMPLES0
    ret

; The walk's point becomes the next sample (if there is room): wRSdS..wRPhi, 8 bytes
Sample:
    ld a, [wRNS]
    cp R_SAMPLES
    ret nc
    inc a
    ld [wRNS], a
    ld a, [wRSP]
    ld e, a
    ld a, [wRSP + 1]
    ld d, a
    ld hl, wRSdS
    REPT 8
        ld a, [hl+]
        ld [de], a
        inc de
    ENDR
    ld a, e
    ld [wRSP], a
    ld a, d
    ld [wRSP + 1], a
    ret

; bc = a x e, unsigned bytes, by quarter squares (as MulU8, in line).  Keeps d, e.
MACRO QMUL
    ld b, a
    add e
    ld l, a
    ld a, HIGH(QsqLo)
    adc 0
    ld h, a
    ld c, [hl]                  ; q(a + e)
    inc h
    inc h
    ld a, b
    ld b, [hl]
    sub e
    jr nc, .qPos\@
    cpl
    inc a
.qPos\@
    ld l, a
    ld h, HIGH(QsqLo)
    ld a, c
    sub [hl]                    ; - q(|a - e|)
    ld c, a
    ld h, HIGH(QsqHi)
    ld a, b
    sbc [hl]
    ld b, a
ENDM

; bc = a (signed) x e (unsigned).  Keeps e; d is lost.
MACRO SMUL
    ld d, a
    bit 7, a
    jr z, .sPos\@
    cpl
    inc a
.sPos\@
    QMUL
    bit 7, d
    jr z, .sDone\@
    xor a
    sub c
    ld c, a
    sbc a
    sub b
    ld b, a
.sDone\@
ENDM

; Where a thing on the road shows, in the picture on screen: de = its place along the race
; (units), b = across the road (signed units).  Carry if it does not show; else c = its ground
; line's depth d (1 at the horizon, up to 96) and b = its screen x.  (UpdateRivals, UpdateObject)
; Its point: the last sample at or before it, then t on along the heading there and x across;
; then as Project would put it, but only to the whole line and pixel.
ProjectOnRoad:
    ld a, 2
    ldh [rSVBK], a
    ld a, b
    ld [wPOX], a
    ld a, [wRShownNS]           ; the samples on screen (none yet: nothing shows)
    or a
    jp z, .hidden
    ld b, a
    ld hl, wRShownSCar          ; along the road from the car
    ld a, e
    sub [hl]
    ld e, a
    inc hl
    ld a, d
    sbc [hl]
    ld d, a
    ld a, [wRShown]
    add HIGH(SAMPLES0)
    ld h, a
    ld l, LOW(SAMPLES0)
    ld a, e                     ; how far past the first, / 64: the samples are on the 64s from
    sub [hl]                    ; the car and 64 or more apart, so the one wanted is no later
    ld c, a                     ; than that one
    inc l
    ld a, d
    sbc [hl]
    bit 7, a
    jp nz, .hidden              ; (before the first: behind the camera)
    cp 64
    jr nc, .last
    sla c
    rla
    sla c
    rla
    cp b
    jr c, .guess
.last
    ld a, b
    dec a
.guess
    ld b, a
    inc b                       ; (that many to look back through)
    add a
    add a
    add a
    add LOW(SAMPLES0)
    ld l, a
.back
    ld a, e
    sub [hl]
    ld c, a                     ; (t, how far past it)
    inc l
    ld a, d
    sbc [hl]
    jr z, .found
    rla
    jp nc, .hidden              ; 256 or more past it (past the picture's end, or a gap)
    ld a, l
    sub 9
    ld l, a
    dec b
    jr nz, .back
    jp .hidden
.found
    inc l                       ; -> its u
    push hl
    ld a, l                     ; 64 sin, 64 cos of the heading on from it (a 256th of a turn)
    add S_A - S_U
    ld l, a
    ld a, [hl+]
    add 128
    ld a, [hl]
    adc 0
    ld l, a
    ld h, HIGH(RSin8)
    ld e, c                     ; (e = t)
    ld a, [hl]
    ld [wPOS], a
    ld a, l
    add 64
    ld l, a
    ld a, [hl]
    ld [wPOC], a
    ; along: t (sin, cos); across: x (cos, -sin).  (x 64: / 8 to 13.3 below)
    SMUL                        ; t cos
    push bc
    ld a, [wPOS]
    SMUL                        ; t sin
    push bc
    ld a, [wPOX]                ; |x|, its sign onto sin and cos
    bit 7, a
    jr z, .xPos
    cpl
    inc a
    ld e, a
    ld a, [wPOS]
    cpl
    inc a
    ld [wPOS], a
    ld a, [wPOC]
    cpl
    inc a
    ld [wPOC], a
    jr .xKnown
.xPos
    ld e, a
.xKnown
    ld a, [wPOC]
    SMUL                        ; x cos
    pop hl
    add hl, bc                  ; t sin + x cos
    push hl
    ld a, [wPOS]
    SMUL                        ; x sin
    pop de
    pop hl
    ld a, l                     ; t cos - x sin
    sub c
    ld l, a
    ld a, h
    sbc b
    ld h, a
    sra d
    rr e
    sra d
    rr e
    sra d
    rr e
    sra h
    rr l
    sra h
    rr l
    sra h
    rr l
    ld b, h
    ld c, l
    pop hl                      ; + its point
    ld a, [hl+]
    add e
    ld e, a
    ld a, [hl+]
    adc d
    ld d, a                     ; de = u
    ld a, [hl+]
    add c
    ld c, a
    ld a, [hl]
    adc b
    ld h, a
    ld l, c                     ; hl = z
    ; in front of the near plane?
    bit 7, h
    jp nz, .hidden
    ld a, l
    sub LOW(R_ZN)
    ld a, h
    sbc HIGH(R_ZN)
    jp c, .hidden
    ; z = m 2^k (m 256..511), as Project: c = k - 2, a = m's low byte
    ld a, h
    cp 8
    jr c, .k2
    cp 16
    jr c, .k3
    cp 32
    jr c, .k4
    cp 64
    jr c, .k5
    ld a, l
    rlca
    rlca
    and 3
    ld c, a
    ld a, h
    add a
    add a
    or c
    ld c, 4
    jr .normed
.k5
    ld a, l
    rlca
    rlca
    rlca
    and 7
    ld c, a
    ld a, h
    add a
    add a
    add a
    or c
    ld c, 3
    jr .normed
.k4
    ld a, l
    swap a
    and $0F
    ld c, a
    ld a, h
    swap a
    and $F0
    or c
    ld c, 2
    jr .normed
.k3
    ld a, l
    rrca
    rrca
    rrca
    and $1F
    ld c, a
    ld a, h
    rrca
    rrca
    rrca
    and $E0
    or c
    ld c, 1
    jr .normed
.k2
    ld a, l
    rrca
    rrca
    and $3F
    ld c, a
    ld a, h
    rrca
    rrca
    and $C0
    or c
    ld c, 0
.normed
    ld l, a
    ld h, HIGH(RDTH)            ; its line: HORIZON - 1 + DT[m] >> (k - 2), the whole of it
    ld a, [hl]
    inc h
    ld b, [hl]                  ; (RSM: SM[m], for x)
    inc c
    dec c
    jr z, .dDone
    ld h, c
.dShift
    srl a
    dec h
    jr nz, .dShift
.dDone
    cp SKY_END - HORIZON + 1    ; (on ground the far city stands in front of: hidden)
    jp c, .hidden
    cp VISIBLE_D + 1
    jp nc, .hidden
    ld [wPOT], a                ; (d)
    ld a, c
    ld [wPOC], a                ; (k - 2)
    ; x = 80 + (u SM >> 8) >> k
    ld a, e
    ld e, b                     ; (e = SM)
    QMUL                        ; u's low byte x SM: its high byte
    push bc
    ld a, d
    QMUL                        ; u's high byte (as unsigned) x SM
    pop hl
    ld a, c
    add h
    ld c, a
    jr nc, .xNc
    inc b
.xNc
    bit 7, d
    jr z, .xUnsigned
    ld a, b                     ; (u < 0: less SM x 256)
    sub e
    ld b, a
.xUnsigned
    sra b
    rr c
    sra b
    rr c
    ld a, [wPOC]
    or a
    jr z, .xShifted
.xShift
    sra b
    rr c
    dec a
    jr nz, .xShift
.xShifted
    ld a, c                     ; 80 + that, -16..175 or not shown
    add 96
    ld c, a
    ld a, b
    adc 0
    jr nz, .hidden
    ld a, c
    cp 192
    jr nc, .hidden
    sub 16
    ld b, a
    ld a, [wPOT]
    ld c, a
.xOk
    ld a, 1
    ldh [rSVBK], a
    and a
    ret
.hidden
    ld a, 1
    ldh [rSVBK], a
    scf
    ret

; a = how many lines the quick walk has time for before the deadline (a third of a line
; each with quads, a sixth for one side's x; 255 in VBlank).  Keeps c, e.
TimeLines:
    ldh a, [rLY]
    ld d, a
    ld a, [wRLate]
    or a
    jr nz, .late
    ld a, d
    cp 144
    jr nc, .lots                ; (VBlank: the frame's work only starting)
    ld a, [wRDeadline]
    sub 3
    jr .left
.late
    ld a, d
    cp 144
    jr nc, .lateIn
    ldh a, [hVBlank]            ; (round through VBlank into the next frame: none)
    or a
    jr nz, .none
.lateIn
    ld a, R_LATE - 3
.left
    sub d
    jr c, .none
    ld b, a                     ; lines of time
    ld a, [wRMode]
    or a
    ld a, b
    jr z, .thirds
    cp 42
    jr nc, .lots
    add a                       ; x 6
    add b
    add a
    ret
.thirds
    cp 85
    jr nc, .lots
    ld d, a
    add a
    add d                       ; x 3
    ret
.lots
    ld a, 255
    ret
.none
    xor a
    ret

; carry if what would take b lines from now would not end by the deadline: wRDeadline, or
; after the frame's work (RenderLate) R_LATE.  Not in VBlank before the frame's work (its
; start); after it, hVBlank tells the frame's own lines from the next frame's.
DeadlineIn:
    ld a, [wRLate]
    or a
    jr nz, .late
    ld a, [wRDeadline]
    ld c, a
    ldh a, [rLY]
    cp 144
    jr nc, .early
    add b
    dec a
    cp c
    ccf
    ret
.early
    and a
    ret
.late
    ldh a, [rLY]
    cp 144
    jr nc, .lateIn
    ld c, a
    ldh a, [hVBlank]            ; (round through VBlank into the next frame: no time.  A frame
    or a                        ; whose work ended early has all the lines to R_LATE)
    scf
    ret nz
    ld a, c
.lateIn
    add b
    cp R_LATE + 1
    ccf
    ret

; A new race: nothing drawn yet, nothing in the line buffers (InitLines' straight road shows).
RenderReset:
    ld a, R_DEADLINE
    ld [wRDeadline], a
    ld [wRSprDeadline], a
    xor a
    ld [wSpriteLines], a
    ld [wRShownNS], a           ; (nothing on screen to place sprites by yet)
    ld [wRShown], a             ; (0 or 1: work RAM starts out as anything on a real console)
    ld [wRLate], a
    ld [wRPhase], a
    ld [wRoadGen], a
    ld [wRHeld], a
    ld [wRSpec], a
    ld [wRSpecN], a
    ld [wRSpecBad], a
    ld [wRRise], a
    dec a
    ld [wRSinceRise], a
    ld a, R_RISE
    ld [wRRiseNeed], a
    ld a, R_MAXV
    ld [wRCap], a
    xor a
    ldh a, [hFrame]             ; (the first picture shows as soon as it is done)
    sub R_CADENCE
    ld [wRLastShow], a
    ld hl, wRPicPos             ; (its moment: now, till the first is begun)
    ldh a, [hPos]
    ld [hl+], a
    ldh a, [hPos + 1]
    ld [hl+], a
    ldh a, [hPos + 2]
    ld [hl+], a
    ldh a, [hPosCoarse]
    ld [hl+], a
    ldh a, [hSkyX + 1]
    ld [hl+], a
    ld de, wRShowPos
    ld hl, wRPicPos
    REPT 5
        ld a, [hl+]
        ld [de], a
        inc de
    ENDR
    ret

; hl -> vertex a
VertexA:
    swap a
    ld l, a
    and $0F
    ld h, a
    ld a, l
    and $F0
    ld l, a
    add hl, hl                  ; a * 32
    ld de, wVerts
    add hl, de
    ret

; The current point and heading become vertex wRNV: its edge points, in camera space and on
; screen.
EmitV:
    ld a, [wRNV]
    call VertexA
    push hl
    ld a, [wRPU]
    ld [hl+], a
    ld a, [wRPU + 1]
    ld [hl+], a
    ld a, [wRPZ]
    ld [hl+], a
    ld a, [wRPZ + 1]
    ld [hl+], a
    ld a, [wRPhi]
    ld [hl+], a
    ld a, [wRPhi + 1]
    ld [hl+], a
    ld a, [wRPhi]
    ld l, a
    ld a, [wRPhi + 1]
    ld h, a
    ld de, RNrm
    call TabPair                ; bc = 672 sin, de = 672 cos
    pop hl
    push hl
    ld a, l
    add V_LU
    ld l, a
    jr nc, .nc
    inc h
.nc
    ; left = (u - cos, z + sin), right = (u + cos, z - sin)
    ld a, [wRPU]
    sub e
    ld [hl+], a
    ld a, [wRPU + 1]
    sbc d
    ld [hl+], a
    ld a, [wRPZ]
    add c
    ld [hl+], a
    ld a, [wRPZ + 1]
    adc b
    ld [hl+], a
    ld a, [wRPU]
    add e
    ld [hl+], a
    ld a, [wRPU + 1]
    adc d
    ld [hl+], a
    ld a, [wRPZ]
    sub c
    ld [hl+], a
    ld a, [wRPZ + 1]
    sbc b
    ld [hl], a
    pop hl
    push hl
    ld de, V_LU
    add hl, de
    call ProjectSlot
    pop hl
    push hl
    ld de, V_RU
    add hl, de
    call ProjectSlot
    pop hl
    ; still a road that only runs away?  (the chain unbroken to here, both points in front, each
    ; higher than the last vertex's or that one behind)
    ld a, [wRNV]
    ld b, a
    ld a, [wRPre]
    cp b
    jr nz, .counted
    or a
    jr z, .chain                ; (the first vertex starts it)
    ld bc, V_LY
    call .higher
    jr nc, .counted
    ld bc, V_RY
    call .higher
    jr nc, .counted
.chain
    ld hl, wRPre
    inc [hl]
.counted
    ld hl, wRNV
    inc [hl]
    ret
.higher                         ; hl -> vertex, bc = a point's y: carry if it is in front and
    push hl                     ; higher up than the last vertex's (or that is behind)
    add hl, bc
    ld a, [hl+]
    ld e, a
    ld d, [hl]
    ld bc, V_LB - V_LY - 1      ; (its behind flag: V_LB - V_LY on from y, as V_RB - V_RY)
    add hl, bc
    ld a, [hl]
    ld bc, -V_SIZE
    add hl, bc
    or a
    jr z, .inFront
    ld a, [hl]                  ; behind: still the road's start, if the last was behind too
    or a
    jr nz, .yes
    jr .no
.inFront
    ld a, [hl]                  ; the last vertex's: behind?
    or a
    jr nz, .yes
    ld bc, V_LY - V_LB
    add hl, bc
    ld a, e                     ; y < its y?
    sub [hl]
    inc hl
    ld a, d
    sbc [hl]
    pop hl
    ret
.yes
    pop hl
    scf
    ret
.no
    pop hl
    and a
    ret

; hl -> (u, z) of an edge point in a vertex: its (x, y) eight bytes on, if it is in front
ProjectSlot:
    ld a, [hl+]
    ld e, a
    ld a, [hl+]
    ld d, a
    ld a, [hl+]
    ld c, a
    ld a, [hl+]
    ld b, a
    push hl
    ld h, b
    ld l, c
    call InFront
    jr c, .behind
    call Project
    pop hl
    inc hl                      ; (x, y are 8 on from u: 4 on from here)
    inc hl
    inc hl
    inc hl
    ld a, [wPX]
    ld [hl+], a
    ld a, [wPX + 1]
    ld [hl+], a
    ld a, [wPY]
    ld [hl+], a
    ld a, [wPY + 1]
    ld [hl+], a
    inc hl                      ; (in front: its flag, 16 on from u, 0)
    inc hl
    inc hl
    inc hl
    ld [hl], 0
    ret
.behind
    pop hl                      ; (4 on from u)
    ld bc, 12
    add hl, bc
    ld [hl], 1
    ret

; The road from wVerts into the spans, an edge at a time: set up, then RoadUnit until z.  The
; part that only runs away (wRPre vertices) a side at a time, just each edge's x on every line;
; the rest (if any) by quads, the lines the first part reached counting as quad 1's.
RoadInit:
    xor a
    ld [wRResume], a
    ld hl, SPAN_L * 256 + R_TOP ; no line has any yet: left 255, right 0
    ld a, $FF
    REPT R_BOTTOM - R_TOP + 1
        ld [hl+], a
    ENDR
    ld hl, SPAN_R * 256 + R_TOP
    xor a
    REPT R_BOTTOM - R_TOP + 1
        ld [hl+], a
    ENDR
    ld [wRUnit], a
    ld [wRSub], a
    ld [wRStage], a
    ld a, [wRPre]
    cp 2
    ld a, 1
    jr nc, .sides
    ld a, 2                     ; (no part that runs away: all by quads)
    ld [wRStage], a
    xor a
.sides
    ld [wRMode], a
    ret

; One edge of the road: nz while there are more; carry if it would not fit before the deadline
; (then nothing has changed: it is done next time).
RoadUnit:
    xor a
    ld [wRAbort], a
    ld hl, wRUnit               ; (what it changes, kept)
    ld a, [hl+]
    ld [wRKeep], a
    ld a, [hl]
    ld [wRKeep + 1], a
    ld a, [wRMode]
    ld [wRKeep + 2], a
    ld a, [wRStage]
    ld [wRKeep + 3], a
    ld a, [wRQ]
    ld [wRKeep + 4], a
    call RoadUnit1
    push af
    ld a, [wRAbort]
    or a
    jr nz, .putOff
    pop af
    scf                         ; (no carry; z as RoadUnit1 left it)
    ccf
    ret
.putOff
    pop af
    ld a, [wRKeep]
    ld [wRUnit], a
    ld a, [wRKeep + 1]
    ld [wRSub], a
    ld a, [wRKeep + 2]
    ld [wRMode], a
    ld a, [wRKeep + 3]
    ld [wRStage], a
    ld a, [wRKeep + 4]
    call SetQ
    or 1                        ; (more to do)
    scf
    ret

RoadUnit1:
    ld a, [wRStage]
    cp 2
    jr c, .side
    jp z, .tags
    jp .quad
.side
    ; the part that runs away: side wRMode (1 left, 2 right), edge wRUnit to the next vertex;
    ; if it is the whole road, from its last vertex on to the vanishing point
    ld bc, V_LU
    dec a
    jr nz, .sideKnown
    ld bc, V_RU
.sideKnown                      ; (edge after edge while there is time: each one done is kept)
    ld a, [wRUnit]
    ld d, a
    inc a
    ld [wRUnit], a
    ld hl, wRPre
    cp [hl]
    ld a, d
    jr z, .sideEnd
    push bc
    call VertexA
    add hl, bc
    push hl
    ld de, V_SIZE
    add hl, de
    ld d, h
    ld e, l
    pop hl
    call LeanEdge
    pop bc
    ld a, [wRAbort]
    or a
    jr nz, .more                ; (put off: RoadUnit takes it back)
    ld a, [wRUnit]
    ld [wRKeep], a
    push bc
    ld b, R_T_UNIT
    call DeadlineIn
    pop bc
    jr nc, .sideKnown
    or 1
    ret
.sideEnd
    ld a, [wRNV]
    cp [hl]
    jr nz, .sideDone            ; (more road after it: the quads have that)
    ld a, d
    call VertexA
    add hl, bc
    ld d, h
    ld e, l
    call Vanish
.sideDone
    xor a                       ; that side done: the other
    ld [wRUnit], a
    ld hl, wRStage
    inc [hl]
    ld a, 2
    ld [wRMode], a
    ld a, [hl]
    cp 2
    jr nz, .more
    ld a, [wRNV]                ; both sides done: the whole road?
    ld hl, wRPre
    cp [hl]
    ret z
.more
    or 1
    ret
.tags                           ; the rest by quads: the lines the part before reached are quad 1's
    xor a                       ; (from the higher of its last vertex's edge points down; when
    ld [wRMode], a              ; there is no such part, none)
    ld a, 3
    ld [wRStage], a
    ld c, R_BOTTOM + 1
    ld a, [wRPre]
    cp 2
    jr c, .tagTop
    dec a
    call VertexA
    ld de, V_LB                 ; (a point behind the camera is below the screen: the other's
    add hl, de                  ; y, or none at all)
    ld a, [hl]
    ld de, V_RB - V_LB
    add hl, de
    ld b, [hl]
    ld de, V_LY - V_RB
    add hl, de                  ; -> the left point's y
    or a
    jr nz, .leftBehind
    inc b
    dec b
    jr nz, .onlyLeft
    ld a, [hl+]
    ld c, a
    ld b, [hl]                  ; bc = the left point's y
    ld de, V_RY - V_LY - 1
    add hl, de
    ld a, [hl+]
    ld h, [hl]
    ld l, a                     ; hl = the right point's
    ld a, l
    sub c
    ld a, h
    sbc b
    jr nc, .leftHigher
    ld b, h
    ld c, l
    jr .leftHigher
.leftBehind
    inc b
    dec b
    jr nz, .tagTop              ; (both: c = R_BOTTOM + 1, none)
    ld de, V_RY - V_LY
    add hl, de
.onlyLeft
    ld a, [hl+]
    ld c, a
    ld b, [hl]
.leftHigher
    ld a, c                     ; ceil
    add $FF
    ld a, b
    adc 0
    cp R_TOP
    jr nc, .topOk
    ld a, R_TOP
.topOk
    cp R_BOTTOM + 2             ; (below the screen: none of it is quad 1's.  Past R_BOTTOM is
    jr c, .topIn                ; RamWalk's code)
    ld a, R_BOTTOM + 1
.topIn
    ld c, a
.tagTop
    ld hl, SPAN_T * 256 + R_TOP
    ld a, c                     ; lines above c: 0
    sub R_TOP
    jr z, .tag1
    ld b, a
    xor a
.tag0
    ld [hl+], a
    dec b
    jr nz, .tag0
.tag1
    ld a, R_BOTTOM + 1          ; from c down: 1
    sub c
    jr z, .tagged
    ld b, a
    ld a, 1
.tag1Line
    ld [hl+], a
    dec b
    jr nz, .tag1Line
.tagged
    ld a, [wRPre]               ; quads from the last vertex of that part (or the first)
    or a
    jr z, .fromFirst
    dec a
.fromFirst
    ld [wRUnit], a
    ld [wRQBase], a
    xor a
    ld [wRSub], a
    ld a, 2
    call SetQ
    or 1
    ret
.quad                           ; quad wRUnit (vertex to the next): its left side, right side,
    ld a, [wRUnit]              ; far end; then from the last vertex on to the vanishing point
    inc a
    ld hl, wRNV
    cp [hl]
    jr z, .quadVanish
    dec a
    call VertexA
    ld a, [wRSub]
    or a
    ld de, V_LU
    jr z, .quadSide
    dec a
    ld de, V_RU
    jr z, .quadSide
    ld de, V_SIZE + V_LU        ; (the far end: left point to right point)
    add hl, de
    ld d, h
    ld e, l
    inc de
    inc de
    inc de
    inc de
    ld a, 1
    ld [wRChord], a
    call LeanEdge
    xor a
    ld [wRChord], a
    ld [wRSub], a
    ld a, [wRQ]                 ; on to the next quad
    inc a
    call SetQ
    ld hl, wRUnit
    inc [hl]
    jr .quadMore
.quadSide
    add hl, de
    push hl
    ld de, V_SIZE
    add hl, de
    ld d, h
    ld e, l
    pop hl
    call LeanEdge
    ld hl, wRSub
    inc [hl]
.quadMore                       ; (edge after edge while there is time: each one done is kept)
    ld a, [wRAbort]
    or a
    jr nz, .quadStop            ; (put off: RoadUnit takes it back)
    ld a, [wRUnit]
    ld [wRKeep], a
    ld a, [wRSub]
    ld [wRKeep + 1], a
    ld a, [wRQ]
    ld [wRKeep + 4], a
    ld b, R_T_UNIT
    call DeadlineIn
    jp nc, .quad
.quadStop
    or 1
    ret
.quadVanish
    dec a
    call VertexA
    ld a, [wRSub]
    ld de, V_LU
    or a
    jr z, .vanishSide
    ld de, V_RU
.vanishSide
    add hl, de
    ld d, h
    ld e, l
    call Vanish
    ld hl, wRSub
    inc [hl]
    ld a, [hl]
    cp 2
    ret                         ; (z when both are done)

; The last vertex's heading runs on to its vanishing point on the horizon (unless it points
; more than 70 degrees off the camera's: then the road just ends).  de -> an edge point of the
; last vertex: the edge from it to there.
Vanish:
    push de
    ld a, [wRNV]
    dec a
    call VertexA
    ld a, [hl+]                 ; (skip u)
    ld a, [hl+]
    ld a, [hl+]                 ; z: the last vertex must be in front
    ld c, a
    ld a, [hl+]
    ld b, a
    ld a, [hl+]
    ld e, a
    ld d, [hl]
    pop hl
    bit 7, b
    ret nz
    ld a, c
    sub LOW(R_ZN)
    ld a, b
    sbc HIGH(R_ZN)
    ret c
    push hl
    ld h, d
    ld l, e
    call AngOff                 ; (RTan: entries 0..R_TAN_N - 1, then the last R_TAN_N)
    ld a, b
    cp HIGH(R_TAN_N * 2)
    jr c, .lowTan
    jr nz, .highTan
    ld a, c
    cp LOW(R_TAN_N * 2)
    jr c, .lowTan
.highTan
    ld a, c
    sub LOW(2048 - R_TAN_N * 2)
    ld a, b
    sbc HIGH(2048 - R_TAN_N * 2)
    jr nc, .negTan
    pop hl
    ret                         ; (between: past 70 degrees, no vanishing point)
.negTan
    ld a, c                     ; (entries 824.. are 200.. in the table)
    sub LOW(2048 - R_TAN_N * 4)
    ld c, a
    ld a, b
    sbc HIGH(2048 - R_TAN_N * 4)
    ld b, a
.lowTan
    ld hl, RTan
    add hl, bc
    ld a, [hl+]
    ld d, [hl]
    ld e, a                     ; de = vanishing point x (13.3)
    pop hl
    ld a, d
    cp $80
    jr nz, .some
    ld a, e
    or a
    ret z                       ; (-32768: none)
.some
    push hl
    inc hl
    inc hl
    ld a, [hl+]
    ld h, [hl]
    ld l, a
    call InFront                ; (the edge point too)
    pop hl
    ret c
    ld bc, 8
    add hl, bc
    push de
    ld de, wEX0
    call Copy4
    pop hl
    ld a, l
    ld [wEX1], a
    ld a, h
    ld [wEX1 + 1], a
    xor a
    ld [wEY1], a
    ld a, HORIZON - 1
    ld [wEY1 + 1], a
    jp WalkScreen

; a = the quad from now on (wRQ), and into the RAM walk's compares
SetQ:
    ld [wRQ], a
    ld [RamWalk.q1 + 1], a
    ld [RamWalk.q2 + 1], a
    ld [RamWalk.q3 + 1], a
    dec a
    ld [RamWalk.q0 + 1], a
    ret

; ---------------------------------------------------------------------------------------------
; Where the walk starts: the vertex at the start of the sub-segment before the car's, in camera
; space, and the heading there.
Setup:
    ld a, [wRMom + M_POS]       ; (the moment this picture is of: PickMoment)
    ld [wRPicPos], a
    ld a, [wRMom + M_POS + 1]
    ld [wRPicPos + 1], a
    swap a
    and $0F
    ld e, a
    ld a, [wRMom + M_POS + 2]
    ld [wRPicPos + 2], a
    swap a                      ; (hPosCoarse: the same in steps of 16 units)
    and $F0
    or e
    ld [wRPicCoarse], a
    ld a, [wRMom + M_SKY]
    ld [wRPicSky], a
    ; the camera's heading off the road: the facing, 1/192 of a turn 8.8, as 1/65536 (x 4 / 3)
    ld a, [wRMom + M_FACING]
    ld e, a
    ld a, [wRMom + M_FACING + 1]
    ld d, a
    push de
    ld a, 85
    call MulS16U8Hi             ; f / 3 (85 / 256)
    pop de
    add hl, de                  ; theta
    call NegHLr                 ; the road's heading off the camera's, at the car
    ld a, l
    ld [wRPhi], a
    ld a, h
    ld [wRPhi + 1], a
    ; the car's sub-segment and how far into it: s = hPos + PLAYER_Z
    ld a, [wRMom + M_POS + 1]
    add PLAYER_Z
    ld c, a                     ; s units, low
    ld a, [wRMom + M_POS + 2]
    adc 0
    ld b, a                     ; s units, high (chunk)
    ld a, c                     ; sub = s >> 6
    rlca
    rlca
    and 3
    ld e, a
    ld a, b
    add a
    add a
    or e
    ld [wRK], a
    ld a, c                     ; (the car's place, for the sprites)
    ld [wRSCar], a
    ld a, b
    ld [wRSCar + 1], a
    ld a, c                     ; t4 = (s >> 6) & 255 = units & 63, x 4, + fraction >> 6
    and 63                      ; (and the walk starts 64 + that behind the car)
    add 64
    cpl
    inc a
    ld [wRSdS], a
    ld a, $FF
    ld [wRSdS + 1], a
    ld a, c
    add a
    add a
    ld e, a
    ld a, [wRMom + M_POS]
    rlca
    rlca
    and 3
    or e
    ld [wRT4], a
    ; the heading at the start of the sub-segment: phi - L * t4
    ld a, [wRK]
    call Level
    ld [wRL], a
    ld a, [wRT4]
    ld e, a
    ld a, [wRL]
    call MulS8                  ; hl = L * t4
    push hl
    ld a, [wRPhi]
    ld e, a
    ld a, [wRPhi + 1]
    ld d, a
    ld a, e
    sub l
    ld e, a
    ld a, d
    sbc h
    ld d, a                     ; phi at the sub-segment's start
    pop hl
    push de
    sra h                       ; the chord: half way round, phi + L * t4 / 2
    rr l
    add hl, de
    push hl
    ; the centre line under the car: the car is at (0, PLAYER_Z); the centre line x across from it
    ld a, [wRPhi]
    ld l, a
    ld a, [wRPhi + 1]
    ld h, a
    ld de, RSin64
    call TabPair                ; bc = 512 sin, de = 512 cos (of the car's heading off the camera)
    push bc
    call XTimes                 ; x cos
    call NegHLr
    ld a, l
    ld [wRPU], a
    ld a, h
    ld [wRPU + 1], a
    pop de                      ; 512 sin
    call XTimes
    ld de, PLAYER_Z * 8
    add hl, de
    ld a, l
    ld [wRPZ], a
    ld a, h
    ld [wRPZ + 1], a
    ; back along the chord to the sub-segment's start: P -= t4 * (sin, cos)(chord) >> 8
    pop hl                      ; the chord's heading
    ld de, RSin64
    call TabPair
    push de
    ld d, b
    ld e, c
    ld a, [wRT4]
    call MulS16U8Hi
    ld de, wRPU
    call SubFromVar
    pop de
    ld a, [wRT4]
    call MulS16U8Hi
    ld de, wRPZ
    call SubFromVar
    pop de                      ; phi at the sub-segment's start
    ld a, e
    ld [wRPhi], a
    ld a, d
    ld [wRPhi + 1], a
    ; and one sub-segment further back
    ld a, [wRK]
    dec a
    ld [wRK], a
    call Level
    ld [wRL], a
    call Mul128                 ; hl = L * 128: back along phi - L * 128
    push hl
    ld a, [wRPhi]
    sub l
    ld l, a
    ld a, [wRPhi + 1]
    sbc h
    ld h, a
    ld de, RSin64
    call TabPair
    push de
    ld h, b
    ld l, c
    ld de, wRPU
    call SubFromVar
    pop hl
    ld de, wRPZ
    call SubFromVar
    pop hl                      ; L * 128
    add hl, hl                  ; L * 256
    ld a, [wRPhi]
    sub l
    ld [wRPhi], a
    ld a, [wRPhi + 1]
    sbc h
    ld [wRPhi + 1], a
    ret

; hl = hX (8.8) x de (a 512-scaled sine, signed) in 13.3: x |t| / 4 >> 12, t's sign
XTimes:
    ld a, d
    push af
    bit 7, d
    jr z, .tPos
    xor a
    sub e
    ld e, a
    sbc a
    sub d
    ld d, a
.tPos
    srl d
    rr e
    srl d
    rr e
    ld a, e
    ld hl, wRMom + M_X
    ld e, [hl]
    inc hl
    ld d, [hl]
    call MulS16U8Hi
    REPT 4
        sra h
        rr l
    ENDR
    pop af
    bit 7, a
    ret z
    jp NegHLr

; a = sub-segment -> a = its bend, -16..16 (its chunk's, wTrackBend: 32 straight)
Level:
    rrca
    rrca
    and CHUNK_MASK
    add LOW(wTrackBend)
    ld l, a
    ld a, HIGH(wTrackBend)
    adc 0
    ld h, a
    ld a, [hl]
    and $7F
    sub 32
    ret

; hl = a (signed) * 128
Mul128:
    ld l, a
    ld h, 0
    bit 7, a
    jr z, .pos
    dec h
.pos
    ld a, h                     ; hl << 7 = (hl << 8) >> 1
    ld h, l
    ld l, 0
    sra h
    rr l
    ret

; [de] (a 16-bit variable) -= hl
SubFromVar:
    ld a, [de]
    sub l
    ld [de], a
    inc de
    ld a, [de]
    sbc h
    ld [de], a
    ret

; [de] += hl
AddToVar:
    ld a, [de]
    add l
    ld [de], a
    inc de
    ld a, [de]
    adc h
    ld [de], a
    ret

; hl = -hl
NegHLr:
    xor a
    sub l
    ld l, a
    sbc a
    sub h
    ld h, a
    ret

; ---------------------------------------------------------------------------------------------
; On to the next point: 64 units on, or (inside a corner, far off) 128 or a whole chunk.
; Returns nz if the point reached is a vertex (Emit it).
Advance:
    ld a, [wRK]
    call Level
    ld [wRL], a
    ld a, [wRCoarse]            ; (FarOn: the biggest step there is from here)
    or a
    jr z, .fine
    ld c, a                     ; (and no more than it asks)
    ld a, [wRK]
    ld b, 1
    rra
    jr c, .stepKnown
    ld b, 2
    rra
    jr c, .asked
    ld b, 4
.asked
    ld a, c
    cp b
    jr nc, .stepKnown
    ld b, a
    jr .stepKnown
.fine
    ld a, [wRL]
    ld b, 1                     ; how many sub-segments: 1 near
    or a
    jr nz, .corner
    ld a, [wRK]                 ; a straight: a chunk at a time (once on a chunk's start)
    and 3
    jr nz, .stepKnown
    ld b, 4
    jr .stepKnown
.corner
    ld a, [wRPZ + 1]
    bit 7, a
    jr nz, .stepKnown
    cp HIGH(R_LOD1 * 8)
    jr c, .stepKnown
    ld a, [wRK]
    ld c, a
    and 1
    jr nz, .stepKnown           ; (a pair starts on an even sub-segment)
    ld b, 2
    ld a, [wRPZ + 1]
    cp HIGH(R_LOD2 * 8)
    jr c, .stepKnown
    ld a, c
    and 3
    jr nz, .stepKnown           ; (a chunk on its first)
    ld b, 4
.stepKnown
    ld a, b
    ld [wRStep], a
    ld a, [wRL]                 ; hl = L * 128 * step
    ld h, a
    ld l, 0
    ld a, b
    cp 2
    jr z, .turnKnown
    jr nc, .turn4
    sra h
    rr l
    jr .turnKnown
.turn4
    add hl, hl
.turnKnown
    push hl
    ld a, [wRPhi]               ; the chord's heading: phi + L * 128 * step
    add l
    ld l, a
    ld a, [wRPhi + 1]
    adc h
    ld h, a
    ld a, [wRNS]                ; (the last sample's heading on, if it was kept)
    dec a
    cp R_SAMPLES
    jr nc, .noHeading
    ld a, [wRSP]
    ld e, a
    ld a, [wRSP + 1]
    ld d, a
    dec de
    ld a, h
    ld [de], a
    dec de
    ld a, l
    ld [de], a
.noHeading
    ld a, l                     ; its 64-unit step (RSin64 at (angle + 32) >> 6)
    add 32
    ld l, a
    jr nc, .rounded
    inc h
.rounded
    ld a, l
    rlca
    rlca
    rlca
    and %00000110
    ld c, a
    ld a, h
    rlca
    rlca
    rlca
    ld b, a
    and %11111000
    or c
    ld c, a
    ld a, b
    and %00000111
    ld b, a
    ld hl, RSin64
    add hl, bc
    ld a, [hl+]
    ld c, a
    ld b, [hl]                  ; bc = 512 sin
    ld de, 511
    add hl, de
    ld a, [hl+]
    ld e, a
    ld d, [hl]                  ; de = 512 cos
    ld a, [wRStep]              ; x step
    rra
    jr c, .scaled
    sla c
    rl b
    sla e
    rl d
    rra
    jr c, .scaled
    sla c
    rl b
    sla e
    rl d
.scaled
    ld hl, wRPU                 ; P += it
    ld a, [hl]
    add c
    ld [hl+], a
    ld a, [hl]
    adc b
    ld [hl+], a
    ld a, [hl]
    add e
    ld [hl+], a
    ld a, [hl]
    adc d
    ld [hl+], a
    pop de                      ; phi += L * 256 * step
    sla e
    rl d
    ld a, [hl]
    add e
    ld [hl+], a
    ld a, [hl]
    adc d
    ld [hl], a
    ld a, [wRStep]              ; k += step
    ld b, a
    ld hl, wRK
    add [hl]
    ld [hl], a
    ld a, b                     ; and along the road, 64 a sub-segment
    cp 4
    jr nz, .along
    ld hl, wRSdS + 1
    inc [hl]
    jr .alongDone
.along
    rrca
    rrca                        ; (1 -> 64, 2 -> 128)
    ld hl, wRSdS
    add [hl]
    ld [hl+], a
    jr nc, .alongDone
    inc [hl]
.alongDone
    call Sample
    ; far enough?  ahead beyond ZFAR, or across beyond UMAX
    ld a, [wRPZ + 1]
    bit 7, a
    jr nz, .near
    ld b, a
    ld a, [wRPZ]
    sub LOW(R_ZF + 1)
    ld a, b
    sbc HIGH(R_ZF + 1)
    jr nc, .far
.near
    ld a, [wRPU]
    ld l, a
    ld a, [wRPU + 1]
    ld h, a
    bit 7, h
    call nz, NegHLr
    ld a, l
    sub LOW(R_UM + 1)
    ld a, h
    sbc HIGH(R_UM + 1)
    jr nc, .far
    ; a vertex?  in a corner, or where one starts, or the walk's second vertex
    ld a, [wRL]
    or a
    ret nz
    ld a, [wRK]
    call Level
    or a
    ret nz
    ld a, [wRNV]
    cp 2
    jr c, .yes
    xor a
    ret
.far
    ld a, 1
    ld [wRFar], a
.yes
    or 1
    ret

; ---------------------------------------------------------------------------------------------
; carry if z (hl, signed) is nearer than R_ZN.  Keeps de, hl.
InFront:
    bit 7, h
    scf
    ret nz
    ld a, l
    sub LOW(R_ZN)
    ld a, h
    sbc HIGH(R_ZN)
    ret

; ---------------------------------------------------------------------------------------------
; (u, z) in camera space (de, hl; z >= R_ZN) -> wPX (13.3), wPY (8.8)
Project:
    push de
    ld a, h                     ; z = m 2^k, m 256..511: k from z's high byte (z >= R_ZN)
    cp 8
    jr c, .k2
    cp 16
    jr c, .k3
    cp 32
    jr c, .k4
    cp 64
    jr c, .k5
    ld a, l                     ; (k 6: m's low byte = z >> 6)
    rlca
    rlca
    and 3
    ld c, a
    ld a, h
    add a
    add a
    or c
    ld c, 4
    jr .normed
.k5
    ld a, l
    rlca
    rlca
    rlca
    and 7
    ld c, a
    ld a, h
    add a
    add a
    add a
    or c
    ld c, 3
    jr .normed
.k4
    ld a, l
    swap a
    and $0F
    ld c, a
    ld a, h
    swap a
    and $F0
    or c
    ld c, 2
    jr .normed
.k3
    ld a, l
    rrca
    rrca
    rrca
    and $1F
    ld c, a
    ld a, h
    rrca
    rrca
    rrca
    and $E0
    or c
    ld c, 1
    jr .normed
.k2
    ld a, l
    rrca
    rrca
    and $3F
    ld c, a
    ld a, h
    rrca
    rrca
    and $C0
    or c
    ld c, 0
.normed                         ; a = m's low byte, c = k - 2
    ld l, a                     ; d (8.8) = DT[m] >> (k - 2): y = HORIZON - 1 + d
    ld h, HIGH(RDTL)
    ld e, [hl]
    inc h
    ld d, [hl]
    inc h
    ld b, [hl]                  ; (and SM[m], for x)
    ld a, c
    or a
    jr z, .dDone
.dShift
    srl d
    rr e
    dec a
    jr nz, .dShift
.dDone
    ld a, e
    ld [wPY], a
    ld a, d
    add HORIZON - 1
    ld [wPY + 1], a
    pop de                      ; x = 640 + (u * SM[m] >> 8) >> (k - 3)
    ld a, c
    ld [wPK], a
    ld a, e                     ; (as MulS16U8Hi, in line)
    ld e, b
    QMUL                        ; u's low byte x SM: its high byte
    ld a, b
    ld [wPM], a
    ld a, d
    QMUL                        ; u's high byte (as unsigned) x SM
    ld a, [wPM]
    add c
    ld l, a
    ld a, b
    adc 0
    ld h, a
    bit 7, d
    jr z, .uPos
    ld a, h                     ; (u < 0: less SM x 256)
    sub e
    ld h, a
.uPos
    ld a, [wPK]
    dec a                       ; (k - 3)
    jr z, .xDone
    inc a
    jr z, .xUp
    dec a
.xDown
    sra h
    rr l
    dec a
    jr nz, .xDown
    jr .xDone
.xUp
    add hl, hl
.xDone
    ld de, 640
    add hl, de
    ld a, l
    ld [wPX], a
    ld a, h
    ld [wPX + 1], a
    ret

; ---------------------------------------------------------------------------------------------
; An edge between two points in camera space (as WalkCam): hl -> one's slot, de -> the other's.
; Both in front, two lines or more apart and near the screen (the usual): worked out here, in
; registers, and straight to the quick walk.  Otherwise the general way (WalkCam, WalkScreen),
; which gets the same.  (In the part that runs away, hl is vertex i's point and de vertex i + 1's,
; the higher.)
LeanEdge:
    push hl
    ld bc, V_LB - V_LU          ; (behind flags)
    add hl, bc
    ld a, [hl]
    ld h, d
    ld l, e
    add hl, bc
    or [hl]
    pop hl
    jp nz, WalkCam
    ld bc, 8                    ; their screen points: de's as the end 0, hl's as end 1
    push hl
    ld h, d
    ld l, e
    add hl, bc
    ld a, [hl+]
    ld [wEX0], a
    ld a, [hl+]
    ld [wEX0 + 1], a
    ld a, [hl+]
    ld [wEY0], a
    ld e, a
    ld a, [hl]
    ld [wEY0 + 1], a
    ld d, a                     ; de = y0
    pop hl
    add hl, bc
    ld a, [hl+]
    ld [wEX1], a
    ld a, [hl+]
    ld [wEX1 + 1], a
    ld a, [hl+]
    ld [wEY1], a
    ld h, [hl]
    ld l, a                     ; hl = y1
    ld a, h
    ld [wEY1 + 1], a
    ld a, e                     ; end 0 the higher?  (else the ends swap)
    sub l
    ld a, d
    sbc h
    jr c, .sorted
    ld a, l
    ld [wEY0], a
    ld a, h
    ld [wEY0 + 1], a
    ld a, e
    ld [wEY1], a
    ld a, d
    ld [wEY1 + 1], a
    push hl
    ld h, d
    ld l, e
    pop de
    ld a, [wEX0]
    ld b, a
    ld a, [wEX1]
    ld [wEX0], a
    ld a, b
    ld [wEX1], a
    ld a, [wEX0 + 1]
    ld b, a
    ld a, [wEX1 + 1]
    ld [wEX0 + 1], a
    ld a, b
    ld [wEX1 + 1], a
.sorted
    ld a, h
    cp R_BOTTOM + 1             ; last: floor(y1), no lower than R_BOTTOM
    jr c, .lastOk
    ld a, R_BOTTOM
.lastOk
    ld [wELast], a
    cp R_TOP
    ret c                       ; (all of it above the ground: no line takes it)
    ld b, a
    ld a, e                     ; first: ceil(y0)
    add $FF
    ld a, d
    adc 0
    ld [wEFirst], a
    ld c, a
    ld a, b
    cp c
    ret c                       ; (crosses no line on screen)
    ld a, l                     ; dy
    sub e
    ld l, a
    ld a, h
    sbc d
    ld h, a
    cp 2
    jr nc, .long
    ld a, [wRChord]             ; under two lines: the line(s) take both ends' x (a quad's far
    or a                        ; end: none, the next quad's sides have it)
    ret nz
    ld a, [wEX0]
    ld l, a
    ld a, [wEX0 + 1]
    ld h, a
    call WalkScreen.short
    ld a, [wEX1]
    ld l, a
    ld a, [wEX1 + 1]
    ld h, a
    jp WalkScreen.short
.long
    ld a, [wEX0]                ; both ends near the screen?  (-88..391 pixels)
    add LOW(704)
    ld a, [wEX0 + 1]
    adc HIGH(704)
    cp 15
    jp nc, WalkScreen.some
    ld a, [wEX1]
    add LOW(704)
    ld a, [wEX1 + 1]
    adc HIGH(704)
    cp 15
    jp nc, WalkScreen.some
    push hl
    ld b, 6                     ; (a few lines' time at least, or it is put off)
    call DeadlineIn
    pop hl
    jr nc, .inTime
    ld a, 1
    ld [wRAbort], a
    ret
.inTime
    ld a, [wEX0]                ; de = dx
    ld c, a
    ld a, [wEX1]
    sub c
    ld e, a
    ld a, [wEX0 + 1]
    ld c, a
    ld a, [wEX1 + 1]
    sbc c
    ld d, a
    call Log2                   ; hl = log2 dy
    push hl
    ld h, d
    ld l, e
    xor a
    bit 7, h
    jr z, .dxPos
    sub l
    ld l, a
    sbc a
    sub h
    ld h, a
    ld a, 1
.dxPos
    ld [wENeg], a
    ld a, h
    or l
    jr z, .dxZero
    call Log2                   ; log |dx| - log dy
    pop de
    ld a, l
    sub e
    ld l, a
    ld a, h
    sbc d
    ld h, a
    jr .ls
.dxZero
    pop de
    ld hl, $8000                ; (straight down: a slope of 0)
.ls
    push hl
    ld bc, 12 * 256             ; slope = 2^(ls + 12): 9.7 pixels a line, no steeper than 32767
    add hl, bc
    ld b, h
    ld c, l
    call Exp2
    ld a, h
    or a
    jr nz, .sat
    bit 7, d
    jr z, .slopeOk
.sat
    ld de, $7FFF
.slopeOk
    ld a, [wENeg]
    or a
    jr z, .slopePos
    xor a
    sub e
    ld e, a
    sbc a
    sub d
    ld d, a
.slopePos
    ld a, e
    ld [wESlope], a
    ld a, d
    ld [wESlope + 1], a
    pop hl                      ; ls
    ld a, [wEY0]                ; the first line's offset: frac * slope = 2^(log2 frac + ls + 4)
    cpl
    inc a
    jr z, .noFrac
    ld c, a
    ld b, HIGH(RLog8L)
    ld a, [bc]
    add l
    ld l, a
    inc b
    ld a, [bc]
    adc h
    add 4
    ld b, a
    ld c, l
    call Exp2
    ld a, [wENeg]
    or a
    jr z, .offDone
    xor a
    sub e
    ld e, a
    sbc a
    sub d
    ld d, a
    jr .offDone
.noFrac
    ld de, 0
.offDone
    ld a, [wEX0]                ; x = (x0 + 768) * 16 + the offset
    ld l, a
    ld a, [wEX0 + 1]
    add HIGH(768)
    ld h, a
    add hl, hl
    add hl, hl
    add hl, hl
    add hl, hl
    add hl, de
    ld a, [wEFirst]
    ld c, a
    cp R_TOP
    jr nc, .fromTop
    ld a, [wESlope]             ; (the vanishing edges start at HORIZON - 1: a step down)
    ld e, a
    ld a, [wESlope + 1]
    ld d, a
    add hl, de
    ld c, R_TOP
.fromTop
    ld a, [wRResume]            ; put off part way last time: on from there
    or a
    jr z, .fresh
    xor a
    ld [wRResume], a
    ld a, [wRResX]
    ld l, a
    ld a, [wRResX + 1]
    ld h, a
    ld a, [wRResLine]
    ld c, a
.fresh
    ld a, [wELast]
    inc a
    sub c
    ret z
    ret c
    ld e, a                     ; e = lines to go
    push hl
    call TimeLines
    pop hl
    cp e
    jr nc, .allOfIt
    cp 4
    jr nc, .partWay
    ld a, 1
    ld [wRAbort], a
    jp WalkScreen.stopped
.partWay
    ld e, a
    ld a, 1
    ld [wRAbort], a
.allOfIt
    ld a, c
    add e
    ld b, a                     ; b = the line to stop at
    ld a, [wRMode]
    or a
    jr nz, .write
    ld a, b                     ; (quads)
    ld [RamWalk.last + 1], a
    ld a, [wESlope]
    ld [RamWalk.slope + 1], a
    ld a, [wESlope + 1]
    ld [RamWalk.slope + 2], a
    call RamWalk
    jr .walked
.write                          ; (one side of a road that only runs away: just its x)
    ld a, b
    ld [RamWrite.last + 1], a
    ld [RamWriteFast.last + 1], a
    ld a, [wRMode]
    add SPAN_L - 1
    ld b, a
    call OnScreen
    jr nc, .clamped
    ld de, -96 * 128
    add hl, de
    ld a, [wESlope]
    ld e, a
    ld a, [wESlope + 1]
    ld d, a
    call RamWriteFast
    ld de, 96 * 128
    add hl, de
    jr .walked
.clamped
    ld a, [wESlope]
    ld e, a
    ld a, [wESlope + 1]
    ld d, a
    call RamWrite
.walked
    ld a, [wRAbort]
    or a
    ret z
    jp WalkScreen.stopped

; ---------------------------------------------------------------------------------------------
; An edge between two points in camera space: hl -> one's (u, z) in a slot, de -> the other's
; (their screen x, y 4 words on).  Clipped where it passes behind the camera's near plane.
WalkCam:
    push hl
    ld bc, V_LB - V_LU          ; (each point's behind flag, 16 on)
    add hl, bc
    ld a, [hl]
    ld h, d
    ld l, e
    add hl, bc
    add a
    or [hl]
    pop hl
    jr nz, .someBehind
    ld c, 8                     ; both in front: their screen points (8 on), as they are
    add hl, bc
    ld a, [hl+]
    ld [wEX0], a
    ld a, [hl+]
    ld [wEX0 + 1], a
    ld a, [hl+]
    ld [wEY0], a
    ld a, [hl]
    ld [wEY0 + 1], a
    ld h, d
    ld l, e
    add hl, bc
    ld a, [hl+]
    ld [wEX1], a
    ld a, [hl+]
    ld [wEX1 + 1], a
    ld a, [hl+]
    ld [wEY1], a
    ld a, [hl]
    ld [wEY1 + 1], a
    jp WalkScreen
.someBehind
    cp 3
    ret z                       ; (both behind)
    srl a                       ; 2 (the first behind) -> 1; 1 (the second) -> 0
    xor 1
    inc a                       ; (as the clip code below has it: 1 the first, 2 the second)
.clip
    dec a                       ; 0: the first is behind; 2: the second
    jr z, .firstBehind
    push hl                     ; the second is behind: it is A
    ld h, d
    ld l, e
    ld de, wCA
    call Copy4
    pop hl
    push hl
    ld de, wCB
    call Copy4
    pop hl
    ld bc, 8
    add hl, bc
    ld de, wEX0
    call Copy4
    jr .clipped
.firstBehind
    push de
    ld de, wCA
    call Copy4
    pop hl
    push hl
    ld de, wCB
    call Copy4
    pop hl
    ld bc, 8
    add hl, bc
    ld de, wEX0
    call Copy4
.clipped
    call Clip                   ; wCB = where the edge crosses the near plane
    ld a, [wCB]
    ld e, a
    ld a, [wCB + 1]
    ld d, a
    ld a, [wCB + 2]
    ld l, a
    ld a, [wCB + 3]
    ld h, a
    call Project
    ld hl, wPX
    ld de, wEX1
    call Copy4
    jp WalkScreen

; 4 bytes from hl to de
Copy4:
    REPT 4
        ld a, [hl+]
        ld [de], a
        inc de
    ENDR
    ret

; wCA (behind the near plane) to wCB (in front): wCB becomes where the edge crosses the plane,
; t = (ZN - zA) / (zB - zA) of the way (log tables: 8 bits of it is plenty), z = ZN exactly.
Clip:
    ld a, [wCA + 2]             ; ZN - zA
    ld c, a
    ld a, LOW(R_ZN)
    sub c
    ld l, a
    ld a, [wCA + 3]
    ld c, a
    ld a, HIGH(R_ZN)
    sbc c
    ld h, a
    call Log2
    push hl
    ld a, [wCA + 2]             ; zB - zA
    ld c, a
    ld a, [wCB + 2]
    sub c
    ld l, a
    ld a, [wCA + 3]
    ld c, a
    ld a, [wCB + 3]
    sbc c
    ld h, a
    call Log2
    pop de
    ld a, e                     ; log t = log (ZN - zA) - log (zB - zA) + 8 (256ths)
    sub l
    ld c, a
    ld a, d
    sbc h
    add 8
    ld b, a
    call Exp2                   ; h:d:e = t (256 = all the way)
    ld a, h
    or d
    ld a, e
    jr z, .tKnown
    ld a, 255
.tKnown
    push af
    ld a, [wCA]                 ; u = uA + (uB - uA) t
    ld c, a
    ld a, [wCB]
    sub c
    ld e, a
    ld a, [wCA + 1]
    ld c, a
    ld a, [wCB + 1]
    sbc c
    ld d, a
    pop af
    call MulS16U8Hi
    ld a, [wCA]
    add l
    ld [wCB], a
    ld a, [wCA + 1]
    adc h
    ld [wCB + 1], a
    ld a, LOW(R_ZN)
    ld [wCB + 2], a
    ld a, HIGH(R_ZN)
    ld [wCB + 3], a
    ret

; ---------------------------------------------------------------------------------------------
; Visit every line an edge on screen crosses (wEX0, wEY0 to wEX1, wEY1) for quad wRQ.
WalkScreen:
    ; the higher end first (smaller y)
    ld a, [wEY0]
    ld c, a
    ld a, [wEY0 + 1]
    ld b, a
    ld a, [wEY1]
    sub c
    ld a, [wEY1 + 1]
    sbc b
    jr nc, .sorted
    ld hl, wEX0                 ; swap the ends
    ld de, wEX1
    ld b, 4
.swap
    ld c, [hl]
    ld a, [de]
    ld [hl+], a
    ld a, c
    ld [de], a
    inc de
    dec b
    jr nz, .swap
.sorted
    ; first line: ceil(y0); last: floor(y1), no lower than R_BOTTOM
    ld a, [wEY0]
    add $FF
    ld a, [wEY0 + 1]
    adc 0
    ld [wEFirst], a
    ld a, [wEY1 + 1]
    cp R_BOTTOM + 1
    jr c, .lastOk
    ld a, R_BOTTOM
.lastOk
    ld [wELast], a
    cp R_TOP
    ret c                       ; (all of it above the ground: no line takes it)
    ld b, a
    ld a, [wEFirst]
    cp b
    jr z, .some
    ret nc                      ; crosses no line on screen
.some
    ld b, 6                     ; (a few lines' time at least, or the unit is put off to the
    call DeadlineIn             ; next frame, RoadUnit; the quick walk can stop part way below,
    jr nc, .inTime              ; the others must fit whole)
    ld a, 1
    ld [wRAbort], a
    ret
.inTime
    ; dy (8.8): under 2 lines, the line(s) take both ends' x
    ld a, [wEY0]
    ld c, a
    ld a, [wEY1]
    sub c
    ld l, a
    ld a, [wEY0 + 1]
    ld c, a
    ld a, [wEY1 + 1]
    sbc c
    ld h, a                     ; hl = dy
    cp 2
    jr nc, .long
    ld a, [wRChord]             ; (a quad's end under two lines: the next quad's sides have it)
    or a
    ret nz
    ld a, [wEX0]
    ld l, a
    ld a, [wEX0 + 1]
    ld h, a
    call .short
    ld a, [wEX1]
    ld l, a
    ld a, [wEX1 + 1]
    ld h, a
.short                          ; every line first..last on the ground at x hl (13.3)
    call XCode
    ld e, a
    ld a, [wEFirst]
    cp R_TOP
    jr nc, .shortFrom
    ld a, R_TOP
.shortFrom
    ld c, a
    ld a, [wELast]
    cp c
    ret c
.shortLine
    call Visit
    ld a, [wELast]
    cp c
    ret z
    inc c
    jr .shortLine
.long
    ; log2 dy, then dx: sign, log2 |dx|
    call Log2                   ; hl = dy -> hl = log2 (256 a doubling)
    ld a, l
    ld [wELy], a
    ld a, h
    ld [wELy + 1], a
    ld a, [wEX0]
    ld c, a
    ld a, [wEX1]
    sub c
    ld l, a
    ld a, [wEX0 + 1]
    ld c, a
    ld a, [wEX1 + 1]
    sbc c
    ld h, a                     ; hl = dx
    xor a
    ld [wENeg], a
    bit 7, h
    jr z, .dxPos
    inc a
    ld [wENeg], a
    call NegHLr
.dxPos
    ld a, h
    or l
    jr nz, .dxSome
    ld [wELs], a                ; (straight down: a slope of 0)
    ld a, $80
    ld [wELs + 1], a
    jr .dxLogged
.dxSome
    call Log2
    ld a, [wELy]                ; log |dx| - log dy
    ld c, a
    ld a, l
    sub c
    ld [wELs], a
    ld a, [wELy + 1]
    ld c, a
    ld a, h
    sbc c
    ld [wELs + 1], a
.dxLogged
    ; near the screen (both ends -88..407 pixels): the RAM walk, x 9.7 (+96 pixels)
    ld hl, wEX0
    call .nearScreen
    jp nc, .slow
    ld hl, wEX1
    call .nearScreen
    jp nc, .slow
    ld bc, 12 * 256             ; slope = 2^(log |dx| - log dy + 12): 9.7 pixels a line
    call SlopeExp
    ld a, h                     ; (no steeper than 32767)
    or a
    jr nz, .sat16
    ld a, d
    bit 7, a
    jr z, .slope16
.sat16
    ld de, $7FFF
.slope16
    call .signed                ; de = the slope, signed
    ld a, e
    ld [RamWalk.slope + 1], a
    ld a, d
    ld [RamWalk.slope + 2], a
    ld bc, 12 * 256 - 8 * 256   ; the first line's x: x0 + frac * slope (frac / 256 of a line)
    call FracExp
    call .signed                ; de = the offset
    ld a, [wEX0]                ; + (x0 + 768) * 16
    add LOW(768)
    ld l, a
    ld a, [wEX0 + 1]
    adc HIGH(768)
    ld h, a
    add hl, hl
    add hl, hl
    add hl, hl
    add hl, hl
    add hl, de
    ld a, [wEFirst]
    ld c, a
    cp R_TOP
    jr nc, .fromTop
    ld a, [RamWalk.slope + 1]   ; (the vanishing edges start at HORIZON - 1: a step down)
    ld e, a
    ld a, [RamWalk.slope + 2]
    ld d, a
    add hl, de
    ld c, R_TOP
.fromTop
    ld a, [wRResume]            ; put off part way last time: on from there
    or a
    jr z, .fresh
    xor a
    ld [wRResume], a
    ld a, [wRResX]
    ld l, a
    ld a, [wRResX + 1]
    ld h, a
    ld a, [wRResLine]
    ld c, a
.fresh
    ld a, [wELast]
    inc a
    sub c
    ret z
    ret c
    ld e, a                     ; e = lines to go
    push hl
    call TimeLines              ; a = lines there is time for
    pop hl
    cp e
    jr nc, .allOfIt
    cp 4
    jr nc, .partWay
    ld a, 1                     ; (hardly any: put off, from here)
    ld [wRAbort], a
    jr .stopped
.partWay
    ld e, a
    ld a, 1
    ld [wRAbort], a
.allOfIt
    ld a, c
    add e
    ld b, a                     ; b = the line to stop at
    ld a, [wRMode]
    or a
    ld a, b
    jr nz, .write
    ld [RamWalk.last + 1], a
    call RamWalk
    jr .walked
.write                          ; (one side of a road that only runs away: just its x)
    ld [RamWrite.last + 1], a
    ld [RamWriteFast.last + 1], a
    ld a, [wRMode]
    add SPAN_L - 1
    ld b, a
    call OnScreen
    jr nc, .clamped
    ld de, -96 * 128
    add hl, de
    ld a, [RamWalk.slope + 1]
    ld e, a
    ld a, [RamWalk.slope + 2]
    ld d, a
    call RamWriteFast
    ld de, 96 * 128
    add hl, de
    jr .walked
.clamped
    ld a, [RamWalk.slope + 1]
    ld e, a
    ld a, [RamWalk.slope + 2]
    ld d, a
    call RamWrite
.walked
    ld a, [wRAbort]             ; stopped part way: where, for next time
    or a
    ret z
.stopped
    ld a, l
    ld [wRResX], a
    ld a, h
    ld [wRResX + 1], a
    ld a, c
    ld [wRResLine], a
    ld a, 1
    ld [wRResume], a
    ret
.nearScreen                     ; hl -> x (13.3): carry if -88..391 pixels
    ld a, [hl+]
    ld h, [hl]
    ld l, a
    ld de, 704
    add hl, de
    ld a, h
    cp 15
    ret
.signed                         ; de = -de if dx was negative
    ld a, [wENeg]
    or a
    ret z
    xor a
    sub e
    ld e, a
    sbc a
    sub d
    ld d, a
    ret
.slow
    ; far off the screen: 16.8 x, a 24-bit slope, a line at a time (RamSlowQ, RamSlowS), as far
    ; as there is time for
    ld bc, 13 * 256             ; slope = 2^(log |dx| - log dy + 13): 16.8 pixels a line
    call SlopeExp
    ld a, e
    ld [wESlope], a
    ld a, d
    ld [wESlope + 1], a
    ld a, h
    ld [wESlope + 2], a
    ld a, [wENeg]
    or a
    jr z, .slowPos
    ld hl, wESlope
    scf
    REPT 3
        ld a, [hl]
        cpl
        adc 0
        ld [hl+], a
    ENDR
.slowPos
    ld bc, 13 * 256 - 8 * 256
    call FracExp                ; h:d:e = the first line's offset, unsigned
    ld a, e
    ld [wEX], a
    ld a, d
    ld [wEX + 1], a
    ld a, h
    ld [wEX + 2], a
    ld a, [wENeg]
    or a
    jr z, .offPos
    ld hl, wEX
    scf
    REPT 3
        ld a, [hl]
        cpl
        adc 0
        ld [hl+], a
    ENDR
.offPos
    ld a, [wEX0]
    ld l, a
    ld a, [wEX0 + 1]
    ld h, a
    ld c, 0
    bit 7, h
    jr z, .x0p
    dec c
.x0p
    REPT 5                      ; 13.3 -> 16.8
        add hl, hl
        rl c
    ENDR
    ld a, [wEX]
    add l
    ld [wEX], a
    ld a, [wEX + 1]
    adc h
    ld [wEX + 1], a
    ld a, [wEX + 2]
    adc c
    ld [wEX + 2], a
    ld a, [wEFirst]
    ld c, a
.above                          ; (lines above the ground only step: the vanishing edges
    cp R_TOP                    ; start at HORIZON - 1)
    jr nc, .ground
    ld hl, wEX                  ; x += slope
    ld a, [wESlope]
    add [hl]
    ld [hl+], a
    ld a, [wESlope + 1]
    adc [hl]
    ld [hl+], a
    ld a, [wESlope + 2]
    adc [hl]
    ld [hl], a
    inc c
    ld a, c
    jr .above
.ground
    ; Off the screen to the same side on its first line and its last?  Then on every line
    ; between (x only goes one way), and each just takes that side's x: no x to work out.
    ; (wESide: 0 no, else the x + 1.  From the same numbers the walk would use, so the same
    ; lines exactly.)
    xor a
    ld [wESide], a
    ld a, [wELast]
    sub c
    jr c, .sided
    jr z, .sided
    ld b, a                     ; lines after the first
    push bc
    ld hl, wESlope
    ld a, [hl+]
    ld e, a
    ld a, [hl+]
    ld d, a
    ld c, [hl]                  ; c:d:e = the slope
    ld hl, wEX
    ld a, [hl+]
    ld h, [hl]
    ld l, a
    ld a, [wEX + 2]             ; a:h:l = x
.times
    srl b
    jr nc, .noAdd
    add hl, de
    adc c
.noAdd
    sla e
    rl d
    rl c
    inc b
    dec b
    jr nz, .times
    pop bc                      ; a:h = the last line's x, in pixels
    or a
    jr z, .lastIn
    rla
    ld b, 1                     ; (left: x 0)
    jr c, .lastSide
    ld b, 161
    jr .lastSide
.lastIn
    ld a, h
    cp 161
    jr c, .sided
    ld b, 161
.lastSide
    ld a, [wEX + 2]             ; and the first line's
    or a
    jr z, .firstIn
    rla
    ld a, 1
    jr c, .firstSide
    ld a, 161
    jr .firstSide
.firstIn
    ld a, [wEX + 1]
    cp 161
    jr c, .sided
    ld a, 161
.firstSide
    cp b
    jr nz, .sided
    ld [wESide], a
.sided
    ld a, [wRResume]            ; put off part way last time: on from there
    or a
    jr z, .slowFresh
    xor a
    ld [wRResume], a
    ld a, [wRResX]
    ld [wEX], a
    ld a, [wRResX + 1]
    ld [wEX + 1], a
    ld a, [wRResXH]
    ld [wEX + 2], a
    ld a, [wRResLine]
    ld c, a
.slowFresh
    ld a, [wELast]
    inc a
    sub c
    ret z
    ret c
    ld e, a                     ; e = lines to go
    call TimeLines              ; a = lines there is time for (at a quad's rate: a side's
    ld b, a                     ; lines are not so quick here)
    ld a, [wRMode]
    or a
    ld a, b
    jr z, .slowTime
    srl a
.slowTime
    cp e
    jr nc, .slowAll
    cp 4
    jr nc, .slowPart
    ld a, 1                     ; (hardly any: put off, from here)
    ld [wRAbort], a
    ld hl, wEX
    ld a, [hl+]
    ld b, [hl]
    inc hl
    ld d, [hl]
    ld h, b
    ld l, a
    jp .slowStopped
.slowPart
    ld e, a
    ld a, 1
    ld [wRAbort], a
.slowAll
    ld a, c
    add e
    ld b, a                     ; b = the line to stop at
    ld a, [wESide]
    or a
    jp nz, .oneSide
    ld a, [wRMode]
    or a
    jr nz, .slowSide
    ld a, b
    ld [RamSlowQ.last + 1], a
    ld hl, wESlope
    ld a, [hl+]
    ld [RamSlowQ.s0 + 1], a
    ld a, [hl+]
    ld [RamSlowQ.s1 + 1], a
    ld a, [hl]
    ld [RamSlowQ.s2 + 1], a
    ld a, [wRQ]
    ld [RamSlowQ.q1 + 1], a
    ld [RamSlowQ.q2 + 1], a
    ld [RamSlowQ.q3 + 1], a
    dec a
    ld [RamSlowQ.q0 + 1], a
    ld hl, wEX
    ld a, [hl+]
    ld b, [hl]
    inc hl
    ld d, [hl]
    ld h, b
    ld l, a
    call RamSlowQ
    jr .slowWalked
.slowSide
    dec a
    ld a, b
    ld [RamSlowS.last + 1], a
    ld a, SPAN_L
    ld b, $38                   ; (left: jr c, the leftmost stays; right: jr nc)
    jr z, .slowLeft
    inc a
    ld b, $30
.slowLeft
    ld [RamSlowS.page + 1], a
    ld a, b
    ld [RamSlowS.keep], a
    ld hl, wESlope
    ld a, [hl+]
    ld [RamSlowS.s0 + 1], a
    ld a, [hl+]
    ld [RamSlowS.s1 + 1], a
    ld a, [hl]
    ld [RamSlowS.s2 + 1], a
    ld hl, wEX
    ld a, [hl+]
    ld b, [hl]
    inc hl
    ld d, [hl]
    ld h, b
    ld l, a
    call RamSlowS
.slowWalked
    ld a, [wRAbort]             ; stopped part way: where, for next time
    or a
    ret z
    jp .slowStopped
.oneSide                        ; every line takes x a - 1 (0 or 160): c = the first, b = the stop
    dec a
    ld e, a
    ld l, b
    ld a, [wRMode]
    or a
    jr z, .sideQuads
    ld b, SPAN_L
    dec a
    jr nz, .sideRight
.sideLeft                       ; (the leftmost stays)
    ld a, [bc]
    cp e
    jr c, .sideLeftNext
    ld a, e
    ld [bc], a
.sideLeftNext
    inc c
    ld a, c
    cp l
    jr nz, .sideLeft
    jr .sideDone
.sideRight
    inc b
.sideRightLine
    ld a, [bc]
    cp e
    jr nc, .sideRightNext
    ld a, e
    ld [bc], a
.sideRightNext
    inc c
    ld a, c
    cp l
    jr nz, .sideRightLine
    jr .sideDone
.sideQuads                      ; (as Visit)
    ld a, [wRQ]
    ld d, a
    ld h, a
    dec h
.sideQuad
    ld b, SPAN_T
    ld a, [bc]
    cp d
    jr z, .sideWiden
    cp h
    jr z, .sideWiden
    or a
    jr nz, .sideQuadNext
    ld a, d
    ld [bc], a
    dec b
    ld a, e
    ld [bc], a
    dec b
    ld [bc], a
    jr .sideQuadNext
.sideWiden
    ld a, d
    ld [bc], a
    dec b
    ld a, [bc]
    cp e
    jr nc, .sideRKept
    ld a, e
    ld [bc], a
.sideRKept
    dec b
    ld a, [bc]
    cp e
    jr c, .sideQuadNext
    ld a, e
    ld [bc], a
.sideQuadNext
    inc c
    ld a, c
    cp l
    jr nz, .sideQuad
.sideDone
    ld a, [wRAbort]             ; stopped part way: the line, for next time (x is not used)
    or a
    ret z
.slowStopped
    ld a, l
    ld [wRResX], a
    ld a, h
    ld [wRResX + 1], a
    ld a, d
    ld [wRResXH], a
    ld a, c
    ld [wRResLine], a
    ld a, 1
    ld [wRResume], a
    ret

; hl = v (1..65535) -> hl = log2 v, 256 a doubling (RLog: 8 bits of fraction)
Log2:
    ld a, h                     ; (under 256: straight from a table)
    or a
    jr nz, .big
    ld h, HIGH(RLog8L)
    ld a, [hl]
    inc h
    ld h, [hl]
    ld l, a
    ret
.big
    ld b, 15
    bit 7, h
    jr nz, .normed
.shift
    dec b
    add hl, hl
    bit 7, h
    jr z, .shift
.normed
    ld a, h
    sub 128
    add LOW(RLog)
    ld l, a
    ld a, HIGH(RLog)
    adc 0
    ld h, a
    ld l, [hl]
    ld h, b
    ret

; bc = L (signed, 256 a doubling) -> h:d:e = floor(2^(L / 256)), 24 bits (saturating)
Exp2:
    ld a, c
    add a
    ld l, a
    ld a, 0
    adc HIGH(RExp)
    ld h, a
    ld e, [hl]
    inc hl
    ld d, [hl]                  ; de = 2^(f / 256) * 32768
    ld h, 0
    ld a, b
    bit 7, a
    jr nz, .tiny
    sub 15
    ret z
    jr c, .right
    cp 9
    jr nc, .sat
.left
    sla e
    rl d
    rl h
    dec a
    jr nz, .left
    ret
.right
    cpl
    inc a
    cp 8                        ; (8 or more: a byte at once)
    jr c, .rShift
    ld e, d
    ld d, 0
    sub 8
    ret z
.rShift
    srl d
    rr e
    dec a
    jr nz, .rShift
    ret
.tiny
    ld de, 0
    ret
.sat
    ld de, $FFFF
    ld h, $FF
    ret

; h:d:e = 2^(wELs + bc): the slope, unsigned, scaled by bc
SlopeExp:
    ld a, [wELs]
    add c
    ld c, a
    ld a, [wELs + 1]
    adc b
    ld b, a
    jr Exp2

; h:d:e = frac * the slope (frac = how far the first line is below the edge's top, 1/256 of a
; line), scaled by bc: 2^(log2 frac + wELs + bc).  0 if the top is on a line.
FracExp:
    ld a, [wEY0]
    cpl
    inc a
    jr z, .zero
    push bc
    ld l, a
    ld h, 0
    call Log2
    pop bc
    add hl, bc
    ld a, [wELs]
    add l
    ld c, a
    ld a, [wELs + 1]
    adc h
    ld b, a
    jr Exp2
.zero
    ld de, 0
    ld h, 0
    ret

; hl = x (13.3, signed) -> a = its pixel, 0..160
XCode:
    bit 7, h
    jr nz, .left
    ld a, h
    cp 5                        ; 160 * 8 = $500
    jr nc, .right
    ld a, l
    srl h
    rra
    srl h
    rra
    srl h
    rra
    ret
.left
    xor a
    ret
.right
    ld a, 160
    ret

; line c, x e (0..160): by wRMode.  Quads (0): the first quad to reach a line takes it; the
; quad after the one that has it widens it; any other (further on, beside it) leaves it.  One
; side of a road that runs away (1 left, 2 right): its x, the outermost if it comes twice.
; Keeps c, e.
Visit:
    ld a, [wRMode]
    or a
    jr z, .quads
    ld b, SPAN_L
    dec a
    jr nz, .rightSide
    ld a, [bc]
    cp e
    ret c
    ld a, e
    ld [bc], a
    ret
.rightSide
    inc b
    ld a, [bc]
    cp e
    ret nc
    ld a, e
    ld [bc], a
    ret
.quads
    ld b, SPAN_T
    ld a, [wRQ]
    ld d, a
    ld a, [bc]
    cp d
    jr z, .widen
    inc a
    cp d
    jr z, .widen
    dec a
    ret nz
    ld a, d                     ; first
    ld [bc], a
    dec b
    ld a, e
    ld [bc], a
    dec b
    ld [bc], a
    ret
.widen
    ld a, d
    ld [bc], a
    dec b                       ; R
    ld a, [bc]
    cp e
    jr nc, .rKept
    ld a, e
    ld [bc], a
.rKept
    dec b                       ; L
    ld a, [bc]
    cp e
    ret c
    ret z
    ld a, e
    ld [bc], a
    ret

; (Kept in another bank, which has the room: they are only read at power on.)
SECTION "render ram code", ROMX, BANK[RESULT_BANK]
; The quick walks, run from RAM so that the quad, slope and last line are in their instructions:
; hl = x (9.7, +96 pixels), c = the first line.  Each line: its pixel (0..160), then as Visit
; (RamWalk), or just stored (RamWrite: b = the page, de = the slope).  RenderInit copies them.
RamWalkRom:
LOAD "ram walk", WRAM0[SPAN_T * 256 + R_BOTTOM + 1]
RamWalk:
.line
    ld a, l
    add a
    ld a, h
    adc a                       ; a = x + 96 (carry: 256 or more)
    jr c, .right
    sub 96
    jr nc, .code
    xor a
    jr .code
.right
    ld a, 160
.code
    ld e, a
    ld b, SPAN_T
    ld a, [bc]
.q1
    cp 0
    jr z, .widen
.q0
    cp 0
    jr z, .widen
    or a
    jr nz, .next
.q2
    ld a, 0
    ld [bc], a
    dec b
    ld a, e
    ld [bc], a
    dec b
    ld [bc], a
    jr .next
.widen
.q3
    ld a, 0
    ld [bc], a
    dec b                       ; R
    ld a, [bc]
    cp e
    jr nc, .rKept
    ld a, e
    ld [bc], a
.rKept
    dec b                       ; L
    ld a, [bc]
    cp e
    jr c, .next
    ld a, e
    ld [bc], a
.next
.slope
    ld de, 0
    add hl, de
    inc c
    ld a, c
.last
    cp 0
    jr nz, .line
    ret
RamWrite:
.line
    ld a, l
    add a
    ld a, h
    adc a
    jr c, .right
    sub 96
    jr nc, .code
    xor a
    jr .code
.right
    ld a, 160
.code
    ld [bc], a
    add hl, de
    inc c
    ld a, c
.last
    cp 0
    jr nz, .line
    ret
ENDL
RamWalkRomEnd:
    ASSERT RamWalk + (RamWalkRomEnd - RamWalkRom) <= SPAN_T * 256 + 256

; RamWrite for an edge whose ends are both well on screen (OnScreen): no clamps, x without its 96
; pixels (hl less 96 * 128), two lines a turn.  In work RAM bank 2, which is in while Render runs.
RamFastRom:
LOAD "ram write fast", WRAMX[wVerts + (R_MAXV + 1) * V_SIZE], BANK[2]
RamWriteFast:
    ld a, [RamWriteFast.last + 1]   ; (an odd number of lines: the second half first)
    sub c
    rra
    jr c, .second
.pair
    ld a, l
    add a
    ld a, h
    adc a
    ld [bc], a
    add hl, de
    inc c
.second
    ld a, l
    add a
    ld a, h
    adc a
    ld [bc], a
    add hl, de
    inc c
    ld a, c
.last
    cp 0
    jr nz, .pair
    ret
; The slow walks (an edge with an end far off the screen): d:h:l = x (16.8), c = the first
; line; the slope, the last line, the quad or the side are in their instructions (WalkScreen).
; Each line: x's pixel (0 if it is off to the left, 160 off to the right), then as Visit.
RamSlowQ:                       ; quads and tags
.line
    ld a, d
    or a
    jr z, .inRange
    rla
    ld a, 0
    jr c, .code
    ld a, 160
    jr .code
.inRange
    ld a, h
    cp 161
    jr c, .code
    ld a, 160
.code
    ld e, a
    ld b, SPAN_T
    ld a, [bc]
.q1
    cp 0
    jr z, .widen
.q0
    cp 0
    jr z, .widen
    or a
    jr nz, .next
.q2
    ld a, 0
    ld [bc], a
    dec b
    ld a, e
    ld [bc], a
    dec b
    ld [bc], a
    jr .next
.widen
.q3
    ld a, 0
    ld [bc], a
    dec b                       ; R
    ld a, [bc]
    cp e
    jr nc, .rKept
    ld a, e
    ld [bc], a
.rKept
    dec b                       ; L
    ld a, [bc]
    cp e
    jr c, .next
    ld a, e
    ld [bc], a
.next
    ld a, l
.s0
    add 0
    ld l, a
    ld a, h
.s1
    adc 0
    ld h, a
    ld a, d
.s2
    adc 0
    ld d, a
    inc c
    ld a, c
.last
    cp 0
    jr nz, .line
    ret
RamSlowS:                       ; one side of a road that only runs away: the outermost x
.line
    ld a, d
    or a
    jr z, .inRange
    rla
    ld a, 0
    jr c, .code
    ld a, 160
    jr .code
.inRange
    ld a, h
    cp 161
    jr c, .code
    ld a, 160
.code
    ld e, a
.page
    ld b, SPAN_L
    ld a, [bc]
    cp e
.keep
    jr c, .next
    ld a, e
    ld [bc], a
.next
    ld a, l
.s0
    add 0
    ld l, a
    ld a, h
.s1
    adc 0
    ld h, a
    ld a, d
.s2
    adc 0
    ld d, a
    inc c
    ld a, c
.last
    cp 0
    jr nz, .line
    ret
ENDL
RamFastRomEnd:
    ASSERT RamWriteFast + (RamFastRomEnd - RamFastRom) <= wRoadScx

; At power on: the quick walks into RAM.
RenderInit:
    ld de, RamWalkRom
    ld hl, RamWalk
    ld bc, RamWalkRomEnd - RamWalkRom
    call Copy
    ld a, 2
    ldh [rSVBK], a
    ld de, RamFastRom
    ld hl, RamWriteFast
    ld bc, RamFastRomEnd - RamFastRom
    call Copy
    ld a, 1
    ldh [rSVBK], a
    ret

SECTION "render 2", ROMX, BANK[RENDER_BANK]
; carry if both ends of the edge (wEX0, wEX1) are 1..158 pixels across: then every line it
; crosses is on screen, and RamWriteFast gives what RamWrite would.  Keeps bc, hl.
OnScreen:
    ld a, [wEX0]
    ld e, a
    ld a, [wEX0 + 1]
    ld d, a
    call .one
    ret nc
    ld a, [wEX1]
    ld e, a
    ld a, [wEX1 + 1]
    ld d, a
.one                            ; de = x (13.3): carry if 8 <= x < 1272
    ld a, e
    sub 8
    ld a, d
    sbc 0
    ccf
    ret nc                      ; (below 8: no carry)
    ld a, e
    sub LOW(1272)
    ld a, d
    sbc HIGH(1272)
    ret

; ---------------------------------------------------------------------------------------------
; Each ground line's SCX and SCY from its span: the picture's line whose road is as wide, slid
; to where the span is.  A span that runs off one side is matched to a road at least 8 pixels
; wider than what shows, so that edge of it stays off screen.  (No road on it: left > right.)
; All the lines, into this frame's buffer (hBuiltScx: SCX, then SCY's page).
Finalize:
    ld a, [wRFinPage]
    ld d, a
    ld c, R_TOP
.line
    ld b, SPAN_L
    ld a, [bc]
    ld e, a                     ; e = L
    inc b
    ld a, [bc]                  ; R
    sub e
    jr c, .none                 ; (left > right: no road)
    ld l, a                     ; l = R - L
    ld a, e
    or a
    jr z, .leftOff
    ld a, [bc]
    cp 160
    jr z, .leftOnly
.byWidth                        ; l = width, e = L: line, and SCX = its road's left - L
    ld h, HIGH(RWLine)
    ld a, [hl]
    sub c
    ld b, a
    inc h
    ld a, [hl]
    sub e
.put                            ; a = SCX, b = SCY
    ld h, d
    ld l, c
    ld [hl], a
    inc h
    ld [hl], b
    inc c
    ld a, c
    cp R_BOTTOM + 1
    jr nz, .line
    ret
.leftOnly
    ld a, 168                   ; (only the left edge: the line's own depth's road if it is
    sub e                       ; wide enough, else the narrowest that is)
    ld b, a
    ld l, c
    ld h, HIGH(ROwnW)
    ld a, [hl]
    cp b
    jr nc, .ownL
    ld a, b
.ownL
    ld l, a
    jr .byWidth
.leftOff
    ld a, [bc]
    cp 160
    jr z, .full
    ld e, a                     ; only the right edge: SCX = its road's right - R
    add 8
    ld b, a
    ld l, c
    ld h, HIGH(ROwnW)
    ld a, [hl]
    cp b
    jr nc, .ownR
    ld a, b
.ownR
    ld l, a
    ld h, HIGH(RWLine)
    ld a, [hl]
    sub c
    ld b, a
    inc h
    inc h
    ld a, [hl]
    sub e
    jr .put
.full
    ld a, R_FULL_LINE
    sub c
    ld b, a
    xor a
    jr .put
.none                           ; no road: the picture's line for its depth, past the verge
    ld a, c
    sub HORIZON                 ; (ROffLine: from d = 1)
    ld l, a
    ld h, HIGH(ROffLine)
    ld a, [hl]
    sub c
    ld b, a
    inc h
    ld a, [hl]
    jr .put

; ---------------------------------------------------------------------------------------------
; Multiplies.

; hl = angle -> bc = byte offset of entry (angle + 32) >> 6 in a word table
AngOff:
    ld a, l
    add 32
    ld l, a
    jr nc, .nc
    inc h
.nc
    ld a, l
    rlca
    rlca
    rlca
    and %00000110
    ld c, a
    ld a, h
    rlca
    rlca
    rlca
    ld b, a
    and %11111000
    or c
    ld c, a
    ld a, b
    and %00000111
    ld b, a
    ret

; hl = angle, de = a 1280-word table -> bc = table[i], de = table[i + 256]
TabPair:
    push de
    call AngOff
    pop hl
    add hl, bc
    ld a, [hl+]
    ld c, a
    ld a, [hl]
    ld b, a
    ld de, 511
    add hl, de
    ld a, [hl+]
    ld e, a
    ld d, [hl]
    ret

; hl = floor(de * a / 256): de signed, a unsigned.  Trashes bc, de.
MulS16U8Hi:
    ld b, d                     ; (b: the sign)
    ld d, a
    ld a, e
    ld e, d                     ; e = the multiplier (MulU8 keeps it)
    push bc
    call MulU8                  ; low byte x m
    pop bc
    ld c, h
    ld a, b
    push bc
    call MulU8                  ; high byte (as unsigned) x m
    pop bc
    ld a, l
    add c
    ld l, a
    jr nc, .nc
    inc h
.nc
    bit 7, b
    ret z
    ld a, h                     ; (negative: less m * 256)
    sub e
    ld h, a
    ret

; ---------------------------------------------------------------------------------------------
SECTION "render tables", ROMX, BANK[RENDER_BANK], ALIGN[8]
RDTL:    INCBIN "build/r_dtl.bin"         ; (page aligned: these are looked up by page)
RDTH:    INCBIN "build/r_dth.bin"
RSM:     INCBIN "build/r_sm.bin"
RSin8:   INCBIN "build/r_sin8.bin"         ; 64 sin of i / 256 of a turn (cos: 64 on), page aligned
    ASSERT RDTH == RDTL + 256 && RSM == RDTL + 512 && LOW(RSin8) == 0
RWLine:  INCBIN "build/r_wline.bin"
RWLeft:  INCBIN "build/r_wleft.bin"
RWRight: INCBIN "build/r_wright.bin"
ROffLine: INCBIN "build/r_offline.bin"
ROffScx: INCBIN "build/r_offscx.bin"
ROwnW:   INCBIN "build/r_ownw.bin"            ; (by line: the road's width at its own depth)
    ASSERT RWLeft == RWLine + 256 && RWRight == RWLine + 512 && ROffScx == ROffLine + 256
RSin64:  INCBIN "build/r_sin64.bin"
RNrm:    INCBIN "build/r_nrm.bin"
RTan:    INCBIN "build/r_tan.bin"
RLog:    INCBIN "build/r_log.bin"
    ds ALIGN[8]
RLog8L:  INCBIN "build/r_log8l.bin"       ; (log2 of 1..255, as Log2 has it: low bytes, then high)
RLog8H:  INCBIN "build/r_log8h.bin"
    ASSERT RLog8H == RLog8L + 256
    ds ALIGN[8]
RExp:    INCBIN "build/r_exp.bin"

    ASSERT wRPU == wRSdS + 2 && wRPZ == wRSdS + 4 && wRPhi == wRSdS + 6
