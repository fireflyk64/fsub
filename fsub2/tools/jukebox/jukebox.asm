; A one-song player for listening to a hUGETracker song on its own (tools/jukebox/play.sh):
; the song's tick from VBlank, as the game has it (PlaySong), and nothing else.
include "include/hardware.inc"

SECTION "vblank", ROM0[$40]
    jp VBlank

SECTION "head", ROM0[$100]
    nop
    jp Start
    ds $150 - @, 0

SECTION "main", ROM0
Start:
    di
    ld sp, $E000
    ld a, $80
    ldh [rAUDENA], a
    ld a, $FF
    ldh [rAUDTERM], a
    ld a, $77
    ldh [rAUDVOL], a
    ld de, note_table_rom                   ; the driver plays from a RAM copy (as fsub2 does)
    ld hl, wNoteTable
    ld bc, 144
.copy
    ld a, [de]
    ld [hl+], a
    inc de
    dec bc
    ld a, b
    or c
    jr nz, .copy
    ld a, BANK(SONG)
    ld [rROMB0], a
    ld hl, SONG
    call hUGE_init
    ld a, 1
    ld [wPlaying], a                        ; (play.py records from here: not the boot ROM's chime)
    ld a, IEF_VBLANK
    ldh [rIE], a
    xor a
    ldh [rIF], a
    ei
.idle
    halt
    jr .idle

VBlank:
    push af
    push bc
    push de
    push hl
    call hUGE_dosound
    pop hl
    pop de
    pop bc
    pop af
    reti

SECTION "notes", WRAM0
wNoteTable:: ds 144
wPlaying:: ds 1
