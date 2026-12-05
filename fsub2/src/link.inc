; ---------------------------------------------------------------------------------------
; Two players over the link cable (src/link.asm): the numbers and the pump.
DEF MODE_RACE     EQU 0                     ; the menu's MODE line (the same numbers as fsub's,
DEF MODE_PRACTICE EQU 1                     ; whose web page writes MODE_LINK when two players
DEF MODE_LINK     EQU 2                     ; pair up)
DEF MODE_LEARN    EQU 3                     ; a race, but never ranked out

DEF LINK_MASTER   EQU 1                     ; wLinked: this console clocks the cable
DEF LINK_SLAVE    EQU 2
DEF LINK_CALL     EQU $AA                   ; "anyone there?" from whoever pressed Start
DEF LINK_ANSWER   EQU $55                   ; what a waiting console has loaded
DEF LINK_N        EQU 9                     ; bytes in a packet: sync, 4 player, 3 rival, checksum
DEF LINK_TIMA     EQU 256 - 8               ; the master leaves 8 timer ticks (1 ms at double
                                            ; speed) between bytes, for the other side to notice
                                            ; one and load the next
DEF LINK_DIV_GAP  EQU 16                    ; (the original Game Boy: the same 1 ms, by DIV)
DEF LINK_TIMEOUT  EQU 180                   ; frames without a good packet before giving up

; A safe place to look at the cable: a and the flags are free.
MACRO LINK_PUMP
    ld a, [wLinked]
    or a
    call nz, LinkPump
ENDM
