; The music, and every write to the sound's registers.
;
; The Game Boy game's songs (fsub2/design/sound/*.uge, played there by hUGEDriver) as
; tools/gen_music.py makes them for this driver: see its head for the format and for which
; voice plays what.  The driver and the songs are in banks of their own, BANK_MUSIC and the
; next (MUSIC_BANKS): each is this driver (MUSIC_DRV bytes at $8000, the same bytes in every
; one) and then the tables and some of the songs.
;
;   MusicStart   A = the track (0..4): its song from the top; the car's sounds as at the
;                start of a race (sound.s's variables cleared, the engine's note as
;                EngineApply leaves it).  Only notes the request: any bank, any time.
;   MusicStop    all sound off, until the next MusicStart.
;   MusFrame     the vertical blank calls it once a frame with a music bank at $8000 (Nmi in
;                main.s: `musBank`, and the main program's bank put back after).
;
; Who writes what: this file writes all the sound's registers ($4000-$4015, $5000-$5015),
; in MusFrame, and nothing else does.  The main program's DriveSound (sound.s) only sets
; variables (sEng*, sNoi*, wSfxMuted), which MusFrame reads when sndBusy is clear.
;
; The voices: the console's pulse 1 and 2 are the Game Boy's (the same duties; the envelope
; and the length counter stepped here, in the Game Boy's time: 64 and 256 a second); the
; Game Boy's wave channel is the triangle or the MMC5's second pulse, as the instrument's
; note table says for each note; noise is the console's noise, the song's drums or the
; car's effect (the effect has it while wSfxMuted is set, as on the Game Boy); the engine's
; note is the MMC5's first pulse, so the song keeps its second channel.
;
; Effects: of hUGEDriver's sixteen the five songs use two, Bxx (position jump) and Fxx (set
; speed), and those are here; gen_music.py stops at any other.
;
; Time: MusFrame runs inside the vertical blank's interrupt, after its screen work, with
; interrupts held off (as the 6502 leaves them in a handler).  Measured (tools/check_music.py
; cost, all five songs whole): 600 to 780 cycles a frame on average, 1,660 at most with a
; song, the engine's note and an effect starting; 2,830 in the one frame a song starts.  With
; the Nmi's own 700 that is done long before the first line interrupt (scanline 39, 6,800
; cycles after the blank starts).  It never uses the MMC5's multiplier.

.include "music.inc"

; (BANK_GAME + 3 is the integrator's BANK_REND: until that bank is in this tree the Makefile
; packs an empty one in its place)
.ifdef SOLO
BANK_MUSIC = BANK_GAME - 2
.else
BANK_MUSIC = BANK_GAME + 4
.endif

; The NES's arrangement (beyond the Game Boy's four voices):
;   drums      the songs' Hat, Snare and Kick (gen_music.py marks their instruments by name)
;              are played as NES drums: the noise by a table a frame (DrumVol, DrumPer); the
;              kick also sweeps the triangle down for a few frames (KickTriLo/Hi), over the
;              bass it may have.  (On the Game Boy the hat and the snare are silent: the
;              noise's first bit comes out after the note has ended.)
;   sub-bass   (MMC5) when the bass is on the MMC5's pulse, the triangle plays it too, an
;              octave down: the same timer is an octave lower on the triangle.
;   echo       (MMC5) when the bass is on the triangle, the MMC5's pulse is free: it plays
;              the lead ECHO_N - ... frames late (3 rows), at half the volume.
ECHO_N = 32                                 ; (the ring: 32 frames)
MMC5_SND = $5000                            ; the MMC5's two pulses: $5000-$5003, $5004-$5007
MMC5_SNDON = $5015

.segment "ZEROPAGE"
musBank: .res 1                             ; the music's bank at $8000 in the vertical blank (0: none yet)
mNew:    .res 1                             ; asked for: 1 + the track to start, $FF: stop
mP:      .res 2                             ; (the driver's two pointers)
mQ:      .res 2

.segment "WBSS"
.ifdef MUSDEBUG
musMute: .res 1                             ; a test's: bits 0..4 silence pulse 1, 2, the bass,
.endif                                      ; noise, the engine
musVars:
musOn:   .res 1
mSong:   .res 2                             ; the song (its bank is musBank)
mOrdBase: .res 2                            ; ... its orders: 8 bytes each
mOrders: .res 1
mTempo:  .res 1                             ; frames a row (hUGEDriver's ticks_per_row)
mTick:   .res 1
mRow:    .res 1
mOrder:  .res 1
mBreak:  .res 1                             ; a position jump waits for the row's end
mNext:   .res 1                             ; ... to this order + 1 (0: the next one)
mCell:   .res 1
mNote:   .res 1
mIns:    .res 1
chPatLo: .res 4                             ; the four channels: where in the pattern,
chPatHi: .res 4
chWait:  .res 4                             ; ... empty rows to go,
chDictLo: .res 4                            ; ... the cells
chDictHi: .res 4
vCtl:    .res 2                             ; the pulses: $30 | duty << 6
vLo:     .res 2                             ; ... the timer
vHi:     .res 2
vLast:   .res 2                             ; ... its high byte as last written ($FF: not yet)
eVol:    .res 4                             ; the envelopes (channels 1, 2 and 4): the volume now
ePace:   .res 4                             ; ... 64ths of a second a step (0: steady)
eUp:     .res 4                             ; ... not 0: rising
eRemLo:  .res 4                             ; ... 64ths to the next step, 8.8 (a step at 0 or
eRemHi:  .res 4                             ;     under: the pace added back)
eLen:    .res 4                             ; ... frames until the length counter cuts (0: none)
bOn:     .res 1                             ; the wave channel: a note is playing
bMute:   .res 1                             ; ... its instrument is silent
bTab:    .res 2                             ; ... its instrument's note table
bLo:     .res 1
bHi:     .res 1
bCtl:    .res 1                             ; ... 0 the triangle, or the MMC5 pulse's byte
bLast:   .res 1
nPer:    .res 1                             ; noise: $400E
nWait:   .res 1                             ; ... frames until the first bit is out (255: never)
gVol:    .res 1                             ; the engine: volume, timer
gLo:     .res 1
gHi:     .res 1
gLast:   .res 1
gFreq:   .res 2                             ; ... the pitch gLo, gHi were worked out for
dNoiTrig: .res 1                            ; DriveSound's requests as last seen
dNoiPit: .res 1
mEcho:   .res 1                             ; the song has the echo (SongEcho)
dDrum:   .res 1                             ; the NES's drums: the noise's place in DrumVol (0: none)
dTri:    .res 1                             ; ... the kick's in KickTriLo (0: none): it has the triangle
.ifndef SOLO
xPos:    .res 1                             ; the echo: where the lead's frame goes in the ring
xLast:   .res 1                             ; ... the timer's high byte last written
xDel:    .res 1                             ; ... 3 x the tempo, less 1 (MusTempo)
xVol:    .res ECHO_N                        ; the lead's frames: $4000's byte, the timer
xLo:     .res ECHO_N
xHi:     .res ECHO_N
.endif
musVarsEnd:

; ----------------------------------------------------------------------------------------
; The fixed bank's part
; ----------------------------------------------------------------------------------------
.segment "CODE"

.proc MusicStart
    clc
    adc #1
    .byte $2C                               ; (bit abs: skips the next two bytes)
.endproc
.proc MusicStop
    lda #$FF
    sta mNew
    lda musBank
    bne :+
    lda #BANK_MUSIC | $80
    sta musBank
:   rts
.endproc

; ----------------------------------------------------------------------------------------
; The driver: MUSIC_DRV bytes at $8000 of every music bank
; ----------------------------------------------------------------------------------------
.segment "MUSIC"

.ifdef MUSDEBUG
.macro DBGMUTE bit, quiet
    pha
    lda musMute
    and #bit
    beq :+
    pla
    lda #quiet
    pha
:   pla
.endmacro
.else
.macro DBGMUTE bit, quiet
.endmacro
.endif

; Channel k (0, 1, 3): its length counter and its envelope, a frame on (in MusFrame, inline).
; The Game Boy steps an envelope every `pace` 64ths of a second; a frame is 1.065 of them
; ($111 in 8.8): the time left to the next step counts down by that, and at 0 or under a step
; is made and the pace added back (more than once, if the pace is 1).
.macro MUS_ENV k
    .local env, step, up, again, out
    lda eLen + k
    beq env
    dec eLen + k
    bne env
    lda #0                                  ; cut
    sta eVol + k
    sta ePace + k
env:
    lda ePace + k
    beq out
    sec
    lda eRemLo + k
    sbc #$11
    sta eRemLo + k
    lda eRemHi + k
    sbc #1
    sta eRemHi + k
    bmi step
    bne out
    lda eRemLo + k
    bne out
step:
    lda eUp + k
    bne up
    lda eVol + k
    beq again
    dec eVol + k
    jmp again
up:
    lda eVol + k
    cmp #15
    bcs again
    inc eVol + k
again:
    clc
    lda eRemHi + k
    adc ePace + k
    sta eRemHi + k
    bmi step
    bne out
    lda eRemLo + k
    beq step
out:
.endmacro

.proc MusFrame
    lda mNew
    beq :+
    jsr MusNew
:   lda musOn
    bne :+
    rts
:
    ; --- the envelopes and the length counters
    MUS_ENV 3
    MUS_ENV 1
    MUS_ENV 0
    ldx nWait
    beq :+
    inx                                     ; (255: for ever)
    beq :+
    dec nWait
:
    ; --- the song: a row every mTempo frames
    lda mSong
    sta mQ
    lda mSong + 1
    sta mQ + 1
    lda mTick
    bne @tick
    ldx #0
:   jsr MusRow
    inx
    cpx #4
    bne :-
@tick:
    inc mTick
    lda mTick
    cmp mTempo
    bne @song
    lda #0
    sta mTick
    lda mBreak
    beq @row
    lda #0
    sta mBreak
    ldx mNext
    beq @order
    sta mNext
    dex
    txa
    jmp @load
@row:
    inc mRow
    lda mRow
    cmp #64
    bne @song
@order:
    ldx mOrder
    inx
    txa
    cmp mOrders
    bcc @load
    lda #0
@load:
    jsr MusOrder
@song:

    ; --- the car's sounds, as DriveSound (sound.s) asks
    lda sndBusy
    beq :+
    jmp @car
:   lda sNoiTrig
    cmp dNoiTrig
    beq @pitch
    sta dNoiTrig                            ; a new noise: the Game Boy's NR42 and NR43 bytes
    lda sNoiPit
    sta dNoiPit
    ldy sNoiPoly
    lda NoisePer, y
    sta nPer
    lda NoiseWait, y
    sta nWait
    ldx #3
    lda #0
    sta eLen + 3
    lda sNoiEnv
    jsr MusSetEnv
    jmp @engine
@pitch:
    lda sNoiPit
    cmp dNoiPit
    beq @engine
    sta dNoiPit                             ; the sound going, at another pitch
    ldy sNoiPoly
    lda NoisePer, y
    sta nPer
@engine:
    lda sEngVol
    sta gVol
    beq @car
    lda sEngFreq                            ; (the timer as last worked out, while the pitch
    cmp gFreq                               ; is the same)
    bne :+
    lda sEngFreq + 1
    cmp gFreq + 1
    beq @car
:   lda sEngFreq
    sta gFreq
    lda sEngFreq + 1
    sta gFreq + 1
    sec                                     ; the Game Boy's period register x -> the timer:
    lda #0                                  ; (2048 - x) * 0.8534 - 1, by the tables
    sbc sEngFreq
    tay
    lda #8
    sbc sEngFreq + 1
    tax
    clc
    lda EngF, y
    adc EngAF, x
    lda EngI, y
    adc EngAL, x
    sta gLo
    lda EngAH, x
    adc #0
    sta gHi
@car:

    ; --- the registers
    lda vCtl
    ora eVol
    DBGMUTE 1, $30
    sta $4000
    lda vLo
    sta $4002
    lda vHi
    cmp vLast                               ; (a write to the high byte restarts the wave: only
    beq :+                                  ; when it changes)
    sta vLast
    ora #$08
    sta $4003
:   .ifdef SOLO
    lda gVol
    beq @second
    ora #$70
    sta $4004
    lda gLo
    sta $4006
    lda gHi
    cmp vLast + 1
    beq @bassStart
    sta vLast + 1
    ora #8
    sta $4007
    jmp @bassStart
@second:
    .endif
    lda vCtl + 1
    ora eVol + 1
    DBGMUTE 2, $30
    sta $4004
    lda vLo + 1
    sta $4006
    lda vHi + 1
    cmp vLast + 1
    beq :+
    sta vLast + 1
    ora #$08
    sta $4007
:
@bassStart:
    ldx #$80                                ; x, y: the triangle's and the MMC5 pulse's bytes
    ldy #$30
    lda bOn
    beq @bass
    lda bMute
    bne @bass
    .ifdef MUSDEBUG
        lda musMute
        and #4
        bne @bass
    .endif
    .ifndef SOLO
    lda bCtl
    beq @tri
    tay
    lda bLo
    sta MMC5_SND + 6
    lda bHi
    cmp bLast
    beq :+
    sta bLast
    ora #$08
    sta MMC5_SND + 7
:   sty MMC5_SND + 4
    ldy #$30
@tri:                                       ; (the MMC5's pulse too: the sub-bass, an octave down)
    .endif
    ldx #$FF
    lda bLo
    sta $400A
    lda bHi
    ora #$08
    sta $400B
@bass:
    lda dTri                                ; the kick has the triangle
    beq @noKick
    tay
    lda KickTriLo - 1, y
    sta $400A
    lda KickTriHi - 1, y
    ora #$08
    sta $400B
    ldx #$FF
    inc dTri
    lda KickTriLo, y                        ; (0 after the last)
    bne :+
    lda #0
    sta dTri
:   ldy #$30
@noKick:
    stx $4008
    .ifndef SOLO
    lda mEcho                               ; a song with its bass on the triangle: the MMC5's
    beq :+                                  ; pulse is the echo's
    jsr MusEcho
    jmp @echoDone
:   lda bCtl                                ; ... else the bass's (written above), or silent
    beq :+
    lda bOn
    beq :+
    lda bMute
    beq @echoDone
:   lda #$30
    sta MMC5_SND + 4
@echoDone:
    .endif

    ldx dDrum                               ; an NES drum: its frame (and not while the car's
    beq @gbNoise                            ; effect has the noise)
    lda wSfxMuted
    bne @gbNoise
    lda DrumPer, x
    sta $400E
    lda DrumVol, x
    beq :+
    inc dDrum
:   ora #$30
    DBGMUTE 8, $30
    sta $400C
    jmp @noiseDone
@gbNoise:
    lda nWait
    beq :+
    lda #0
    beq @noise
:   lda eVol + 3
@noise:
    ora #$30
    DBGMUTE 8, $30
    sta $400C
    lda nPer
    sta $400E
@noiseDone:

    .ifndef SOLO
    lda gVol
    ora #$70                                ; 25% duty, as the Game Boy's
    DBGMUTE 16, $30
    sta MMC5_SND
    lda gLo
    sta MMC5_SND + 2
    lda gHi
    cmp gLast
    beq :+
    sta gLast
    ora #$08
    sta MMC5_SND + 3
:   .endif
    rts
.endproc

; A = the tempo (just set): the echo's delay with it.  Keeps X, Y.
.proc MusTempo
.ifndef SOLO
    sta xDel
    asl a
    adc xDel
    sbc #0                                  ; (the carry clear: less 1)
    sta xDel
.endif
    rts
.endproc

.ifndef SOLO
; The echo: the lead's frame into the ring, the one 3 rows back out on the MMC5's pulse at half
; the volume.  Y = $30 (silent) on the way in.
.proc MusEcho
    ldx xPos
    lda eVol
    lsr a
    ora vCtl
    sta xVol, x
    lda vLo
    sta xLo, x
    lda vHi
    sta xHi, x
    txa                                     ; the frame 3 rows back: X + 1 - 3 x the tempo
    sec
    sbc xDel
    and #ECHO_N - 1
    tay
    inx
    txa
    and #ECHO_N - 1
    sta xPos
    lda xVol, y
    DBGMUTE 16, $30
    sta MMC5_SND + 4
    lda xLo, y
    sta MMC5_SND + 6
    lda xHi, y
    cmp xLast
    beq :+
    sta xLast
    ora #$08
    sta MMC5_SND + 7
:   rts
.endproc
.endif


; A = the Game Boy's envelope byte (volume << 4 | 8 if rising | pace), X = the channel:
; the envelope starts.  Keeps X, Y.
.proc MusSetEnv
    pha
    lsr a
    lsr a
    lsr a
    lsr a
    sta eVol, x
    pla
    pha
    and #7
    sta ePace, x
    pla
    and #8
    sta eUp, x
    lda ePace, x                            ; the first step: the pace less half a 64th (the
    sec                                     ; Game Boy's comes anywhere in the first 64th:
    sbc #1                                  ; half of one, on average)
    sta eRemHi, x
    lda #$80
    sta eRemLo, x
    rts
.endproc

; X = the channel (0..3): its row.  mQ = the song.  Keeps X.
.proc MusRow
    lda chWait, x
    beq @read
    dec chWait, x
    rts
@read:
    lda chPatLo, x
    sta mP
    lda chPatHi, x
    sta mP + 1
    ldy #0
    lda (mP), y
    iny
    cmp #$C0
    bcc @plain
    cmp #$CF                                ; an effect: $CF set speed, $CB position jump
    bne @jump
    lda (mP), y
    sta mTempo
    jsr MusTempo
    bne @fxDone
@jump:
    lda (mP), y
    sta mNext
    lda #1
    sta mBreak
@fxDone:
    iny
    lda (mP), y
    iny
@plain:
    sta mCell
    tya
    clc
    adc chPatLo, x
    sta chPatLo, x
    bcc :+
    inc chPatHi, x
:   lda mCell
    bpl @cell
    cmp #$F0
    beq @none
    and #$3F                                ; empty rows
    sta chWait, x
@none:
    rts
@cell:
    asl a
    tay
    lda chDictLo, x
    sta mP
    lda chDictHi, x
    sta mP + 1
    lda (mP), y
    sta mNote
    iny
    lda (mP), y
    sta mIns
    cpx #2
    beq @wave
    bcs @noise
    ldy mNote                               ; a pulse: the note's timer; with an instrument,
    lda NoteLo, y                           ; its duty, and the envelope starts
    sta vLo, x
    lda NoteHi, y
    sta vHi, x
    ldy mIns
    beq @none
    lda (mQ), y
    sta vCtl, x
@env:
    iny
    lda (mQ), y
    jsr MusSetEnv
    iny
    lda (mQ), y
    sta eLen, x
    rts
@noise:
    lda wSfxMuted                           ; (the car's effect has the channel)
    bne @none
    ldy mIns                                ; an NES drum: its tables from the top
    beq :+
    lda (mQ), y
    bpl :+
    and #$7F
    tay
    lda DrumStart, y
    sta dDrum
    lda #0
    sta nWait
    lda KickTri, y
    beq @drumDone
    sta dTri
@drumDone:
    rts
:   lda #0
    sta dDrum
    ldy mNote
    lda NoisePer, y
    sta nPer
    lda mIns
    beq @none
    lda NoiseWait, y
    sta nWait
    ldy mIns
    bne @env
@wave:
    ldy mIns
    beq @tab
    lda (mQ), y
    sta bMute
    iny
    lda (mQ), y
    sta bTab
    iny
    lda (mQ), y
    sta bTab + 1
@tab:
    lda bTab + 1
    bne :+
    rts
:
    sta mP + 1
    lda bTab
    sta mP
    ldy mNote
    lda (mP), y
    sta bLo
    tya
    clc
    adc #72
    tay
    lda (mP), y
    sta bHi
    tya
    adc #72
    tay
    lda (mP), y
    sta bCtl
    lda #1
    sta bOn
    rts
.endproc

; A = the order: its four patterns, from their tops
.proc MusOrder
    sta mOrder
    ldy #0
    sty mRow
    sty mP + 1
    asl a
    asl a                                   ; (under 128 orders)
    rol mP + 1
    asl a
    rol mP + 1
    clc
    adc mOrdBase
    sta mP
    lda mP + 1
    adc mOrdBase + 1
    sta mP + 1
    ldy #7
    ldx #3
:   lda (mP), y
    sta chPatHi, x
    dey
    lda (mP), y
    sta chPatLo, x
    dey
    lda #0
    sta chWait, x
    dex
    bpl :-
    rts
.endproc

; A = mNew: a song to start, or all sound to stop
.proc MusNew
    pha
    lda #0
    sta mNew
    sta musOn
    lda #$0F                                ; the channels on, and silent
    sta APUSTATUS
    .ifndef SOLO
    lda #$03
    sta MMC5_SNDON
    .endif
    lda #$30
    sta $4000
    sta $4004
    sta $400C
    .ifndef SOLO
    sta MMC5_SND
    sta MMC5_SND + 4
    .endif
    lda #$80
    sta $4008
    lda #$08                                ; no sweep; the length counters loaded (and held)
    sta $4001
    sta $4005
    sta $400B
    sta $400F
    pla
    cmp #MUSIC_SONGS + 1
    bcc :+
    rts                                     ; stop
:   pha
    lda #0
    ldx #musVarsEnd - musVars
:   sta musVars - 1, x
    dex
    bne :-
    ldx #sndVarsEnd - sndVars               ; the car's sounds as at a race's start
:   sta sndVars - 1, x
    dex
    bne :-
    lda wEngine
    bne :+
    lda #4                                  ; (EngineApply)
    sta sEngVol
    lda #<ENGINE_BASE
    sta sEngFreq
    lda #>ENGINE_BASE
    sta sEngFreq + 1
:   lda #$FF
    sta vLast
    sta vLast + 1
    sta bLast
    sta gLast
    sta gFreq + 1                           ; (no pitch yet: over 7)
    .ifndef SOLO
    sta xLast
    lda #$30                                ; (the echo's ring: silent)
    ldx #ECHO_N - 1
:   sta xVol, x
    dex
    bpl :-
    .endif
    lda #$30
    sta vCtl
    sta vCtl + 1
    pla
    tax
    lda SongBank - 1, x                     ; the song's bank in: the driver is the same bytes
    clc                                     ; there, so the next instruction is the next
    adc #BANK_MUSIC
    ora #$80
    sta musBank
.ifdef SOLO
    sta $8001                               ; NMI holds R6 selected
.else
    sta MMC5_PRG8
.endif
    lda SongLo - 1, x
    sta mSong
    sta mQ
    lda SongHi - 1, x
    sta mSong + 1
    sta mQ + 1
    lda SongEcho - 1, x
    sta mEcho
    ldy #0
    lda (mQ), y
    sta mTempo
    jsr MusTempo
    iny
    lda (mQ), y
    sta mOrders
    ldx #0
:   iny
    lda (mQ), y
    sta chDictLo, x
    iny
    lda (mQ), y
    sta chDictHi, x
    inx
    cpx #4
    bne :-
    iny
    lda (mQ), y
    sta mOrdBase
    iny
    lda (mQ), y
    sta mOrdBase + 1
    lda #0
    jsr MusOrder
    lda #1
    sta musOn
    rts
.endproc

; The NES's drums, by gen_music.py's number (1 hat, 2 snare, 3 kick): where each starts in
; DrumVol/DrumPer (a frame a byte, to a volume of 0), and the kick's triangle sweep (KickTri:
; its start in KickTriLo/Hi + 1, 0 none; the sweep ends at a 0)
DrumStart: .byte 0, 1, 6, 17
KickTri:   .byte 0, 0, 0, 1
DrumVol:
    .byte 0
    .byte 6, 4, 2, 1, 0                                 ; hat
    .byte 12, 10, 8, 7, 6, 5, 4, 3, 2, 1, 0             ; snare
    .byte 9, 5, 3, 1, 0                                 ; kick
DrumPer:
    .byte 0
    .byte 0, 0, 1, 1, 1
    .byte 4, 5, 6, 6, 7, 7, 7, 8, 8, 8, 8
    .byte 12, 13, 13, 14, 14
KickTriLo:                                  ; 160, 120, 90, 68, 52 Hz
    .byte <348, <465, <620, <822, <1075, 0
KickTriHi:
    .byte >348, >465, >620, >822, >1075

.assert MusFrame = $8000, error, "MusFrame is the music bank's entry"
