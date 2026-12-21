; The car's sounds (fsub2/src/sound.asm): the engine's note, the effects, the brakes' scrub.
;
; The interface is the Game Boy's:
;
;   Sfx          A = which effect (SFX_SKID, SFX_HIT, SFX_BOOST, SFX_BOOM, SFX_ALARM,
;                SFX_CRUNCH, SFX_ROCK): it plays unless one that matters more is playing or
;                asked for (SfxPriority).  Keeps X and Y.  It only notes the request, in
;                wSfxNew (the effect's number + 1) and wSfxNewPri; DriveSound starts it.
;                    lda #SFX_HIT
;                    jsr Sfx
;   DriveSound   once a step of the game (GameSteps), after the others: the effect asked
;                for starts, the one playing plays on; the engine's note follows wSpeed
;                and the gas (wRev), the brakes scrub.  Reads hKeys, wSpeed, hDriven
;                (the Game Boy's hGameFrame in its DMG build), wEngine.
;   EngineApply  after wEngine changes (1: no engine note), as on the Game Boy.
;   MusicStart   (music.s) also puts all of this as at the start of a race.
;
; On the Game Boy the engine takes the song's second channel and the effects the drums'
; channel while one plays.  Here the engine has a channel of its own (the MMC5's first
; pulse) and the song keeps its second; the effects share the console's noise with the
; drums as there (the effect wins: wSfxMuted).  The effects are the Game Boy's bytes
; (fsub2/design/sound/sfx.txt): its envelope and noise registers, which music.s's tables
; turn into the console's.
;
; Nothing here writes a sound register.  DriveSound leaves what is to be heard in sEng* and
; sNoi*, and the vertical blank's MusFrame (music.s) writes the registers from them; while
; DriveSound is changing them sndBusy is set, and MusFrame waits a frame.

ENGINE_IDLE = 25                            ; the engine's note standing, in units of 10.8 Hz: 271 Hz
ENGINE_MAX  = 230                           ; ... the highest it goes: 2,490 Hz
ENGINE_LOW  = 14                            ; ... and the kick's: 152 Hz
ENGINE_KICK = 12                            ; steps the kick lasts
SFX_SKID    = 0
SFX_HIT     = 2
SFX_BOOST   = 4
SFX_BOOM    = 6
SFX_ALARM   = 8
SFX_CRUNCH  = 10                            ; a rival hit: a crunch falling in pitch
SFX_ROCK    = 12                            ; the rail: a rattle, rocking between two pitches

.ifndef SPEED_MAX
SPEED_MAX   = $0800
.endif

.segment "ZEROPAGE"
wSfxNew:   .res 1         ; (in zero page: either player's game asks for effects; the work
wSfxNewPri: .res 1        ; RAM's bank is that player's)

.segment "WBSS"
.ifndef wSpeed
wSpeed:    .res 2                           ; (drive.s's, when it is ported: then this goes)
.endif
.ifdef MUSDEBUG
dbgSfx:    .res 1                           ; (tools/check_music.py)
.endif
sndVars:                                    ; (MusicStart clears these)
wRev:      .res 1                           ; the engine note's rev on the gas, above the speed's note
wKick:     .res 1                           ; ... steps of its kick left
wGasWas:   .res 1                           ; ... the gas was held last step
wSfxPtr:   .res 2                           ; the effect playing: where in SfxData; + 1: not 0 while it plays
wSfxWait:  .res 1
wSfxPri:   .res 1
wSfxMuted: .res 1                           ; the effect has the noise channel, not the song's drums
hEngineMode: .res 1                         ; the engine's voice: 1 coasting, 2 on the gas
sndBusy:   .res 1                           ; DriveSound is changing what follows
sEngFreq:  .res 2                           ; the engine's note, in units of 10.8 Hz (the second byte not used)
sEngVol:   .res 1                           ; ... its volume (0: none)
sNoiEnv:   .res 1                           ; noise: the Game Boy's NR42 (envelope) and NR43 bytes
sNoiPoly:  .res 1
sNoiTrig:  .res 1                           ; ... counts the sounds started (envelope and pitch)
sNoiPit:   .res 1                           ; ... counts the changes of pitch alone
sndKeys:   .res 1
sndAim:    .res 1
sndD:      .res 1
sndE:      .res 1
sndX:      .res 1
sndVarsEnd:

.segment "GAME"

; The engine note as the menu has it: on or off.
.proc EngineApply
    lda wEngine
    beq @on
    lda #0
    sta sEngVol
    rts
@on:
    lda #1
    sta sndBusy
    lda #0
    sta hEngineMode
    lda #ENGINE_IDLE
    sta sEngFreq
    lda #3
    sta sEngVol
    lda #0
    sta sndBusy
    rts
.endproc

; A = which effect (SFX_*): it plays unless one that matters more is playing.  Keeps X, Y.
.proc Sfx
    stx sndX
.ifdef OBJTEST                              ; (check_objects.py: the sounds a routine asks for)
    ldx tSfxN
    cpx #4
    bcs :+
    sta tSfxLog, x
:   inc tSfxN
.endif
    lsr a
    tax
    lda wSfxPtr + 1
    beq @notPlaying
    lda wSfxPri
    cmp SfxPriority, x
    beq @notPlaying                         ; (the same again: starts over)
    bcs @busy                               ; (something that matters more is playing)
@notPlaying:
    lda wSfxNew
    beq @ask
    lda wSfxNewPri
    cmp SfxPriority, x
    beq @ask
    bcs @busy                               ; (something that matters more is asked for)
@ask:
    lda SfxPriority, x
    sta wSfxNewPri
    inx
    stx wSfxNew                             ; (its number + 1)
@busy:
    ldx sndX
    rts
.endproc

; A sound effect asked for starts (the noise channel taken from the music if it is not ours
; already), and the one playing plays on.  Each step is (envelope, or 0 to change only the
; pitch of the sound already going; the noise register; frames to hold), an envelope of
; $FF ending it; the last hold lets the sound die away before the music has the channel back.
.proc SfxStep
    ldx wSfxNew
    beq @playing
    lda SfxSeqs - 1, x
    sta wSfxPtr
    lda #1
    sta wSfxPtr + 1
    sta wSfxMuted                           ; the music leaves the noise channel alone until it is over
    lda wSfxNewPri
    sta wSfxPri
    lda #0
    sta wSfxNew
    sta wSfxWait
@playing:
    lda wSfxPtr + 1
    beq @out
    lda wSfxWait
    beq @next
    dec wSfxWait
@out:
    rts
@next:
    ldx wSfxPtr
    lda SfxData, x
    cmp #$FF
    beq @over
    cmp #0
    beq @pitch
    sta sNoiEnv                             ; a new sound
    lda SfxData + 1, x
    sta sNoiPoly
    inc sNoiTrig
    bne @hold
@pitch:
    lda SfxData + 1, x                      ; the same sound, at another pitch
    sta sNoiPoly
    inc sNoiPit
@hold:
    lda SfxData + 2, x
    sta wSfxWait
    inx
    inx
    inx
    stx wSfxPtr
    rts
@over:
    lda #0
    sta wSfxPtr + 1
    sta wSfxPri
    sta wSfxMuted                           ; the music's drums again
    rts
.endproc

SfxPriority:                                ; (a more important one is not cut short by a lesser)
    .byte 1, 2, 2, 4, 1, 3, 3
SfxSeqs:
    .byte SfxSkid - SfxData, SfxHit - SfxData, SfxBoost - SfxData, SfxBoom - SfxData
    .byte SfxAlarm - SfxData, SfxCrunch - SfxData, SfxRock - SfxData
SfxData:
SfxSkid:                                    ; a short hiss
    .byte $51, $23, 6, $FF
SfxHit:                                     ; a thud
    .byte $F2, $65, 28, $FF
SfxBoost:                                   ; a rush
    .byte $A5, $14, 48, $FF
SfxBoom:                                    ; the wreck: a long low roar
    .byte $F7, $73, 100, $FF
SfxAlarm:                                   ; low health: a sharp tick
    .byte $B1, $01, 10, $FF
SfxCrunch:                                  ; loud, falling from a hiss to a metallic crack to a thud
    .byte $F2, $34, 2,  0, $45, 2,  0, $56, 2,  0, $6E, 3,  0, $77, 20, $FF
SfxRock:                                    ; rattling along the rail: four knocks, two pitches, dying
    .byte $D1, $66, 4,  $B1, $55, 4,  $91, $66, 4,  $71, $55, 8, $FF

; Every step: the effect playing plays on; the engine note follows the speed, riding above
; it on the gas while there is speed to gain and dropping when you lift, with a rasp; the
; brakes scrub lower as the car slows.
.proc DriveSound
.ifdef OBJTEST                              ; (check_objects.py's logic mode: its tape stands
    lda tMode                               ; in for this module)
    cmp #2
    bne :+
    rts
:
.endif
.ifdef MUSDEBUG
    lda dbgSfx                              ; a test's door to Sfx: the effect + 1, and no more
    beq :+
    sec
    sbc #1
    ldx #0
    stx dbgSfx
    jmp Sfx
:
.endif
    lda #1
    sta sndBusy
    jsr SfxStep
    lda hKeys                               ; sndKeys: the keys (A brakes, as Down does)
    lsr a
    lda hKeys
    bcc :+
    ora #$80
:   sta sndKeys
    ; The engine's note, after SNES F-Zero's (fsub2/README.md "The engine's note"): its pitch
    ; in units of 10.8 Hz.  Off the gas ENGINE_IDLE + 15 x speed; on it the rev is added,
    ; which climbs a unit a step toward 3/8 of that, is dropped when the gas is let go and
    ; kept, falling slowly, for when it is pressed again.  As the gas goes on, the kick:
    ; ENGINE_KICK steps of a low loud note.  (The roughness is put on in music.s, a frame
    ; at a time.)
    lda wSpeed
    lsr a
    lsr a
    lsr a
    lsr a
    sta sndE
    lda wSpeed + 1
    asl a
    asl a
    asl a
    asl a
    ora sndE                                ; speed x 16 / 256 ...
    sec
    sbc wSpeed + 1                          ; ... x 15 / 256, but for a unit
    clc
    adc #ENGINE_IDLE
    sta sndD                                ; the note off the gas
    lsr a
    lsr a
    sta sndE
    lsr a
    clc
    adc sndE
    sta sndAim                              ; where the rev is going
    lda sndKeys
    and #PADF_B
    beq @lift
    lda wGasWas                             ; the gas just pressed: the kick
    bne :+
    lda #ENGINE_KICK
    sta wKick
:   ldx wRev
    inx
    cpx sndAim
    bcc :+
    ldx sndAim
:   stx wRev
    txa
    clc
    adc sndD
    bcc @top
    lda #ENGINE_MAX
    bne @top
@lift:
    lda hDriven
    and #3
    bne :+
    lda wRev
    beq :+
    dec wRev
:   lda wRev
    cmp sndAim
    bcc :+
    lda sndAim
    sta wRev
:   lda sndD
@top:
    cmp #ENGINE_MAX + 1
    bcc :+
    lda #ENGINE_MAX
:   sta sndD                                ; the note
    ldx #1                                  ; the voice: 1 coasting, 2 on the gas, 3 the kick
    lda sndKeys
    and #PADF_B
    sta wGasWas
    beq :+
    inx
:   lda wKick
    beq :+
    dec wKick
    lda #ENGINE_LOW
    sta sndD
    ldx #3
:   stx hEngineMode
    lda wEngine
    beq :+
    lda #0
    sta sEngVol
    beq @brakes
:   lda sndD
    sta sEngFreq
    lda EngineVol - 1, x
    sta sEngVol
@brakes:
    lda sndKeys                             ; the brakes
    bpl @out
    lda wSpeed + 1
    cmp #2
    bcc @out
    lda hDriven
    and #7
    bne @out
    lda wSfxPtr + 1                         ; (a sound effect has the noise channel)
    bne @out
    lda #9
    sec
    sbc wSpeed + 1
    and #7
    asl a
    asl a
    asl a
    asl a
    ora #5
    sta sNoiPoly
    lda #$31
    sta sNoiEnv
    inc sNoiTrig
@out:
    lda #0
    sta sndBusy
    rts
.endproc

EngineVol:                                  ; coasting, on the gas, the kick (the Game Boy's
    .byte 3, 4, 11                          ; envelopes $30, $40 and $B0)
