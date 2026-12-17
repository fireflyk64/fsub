; MMC3 with two fixed 8 KiB banks, ordinary 8 KiB SRAM and vertical mirroring.
; The original cartridge's hardware multiplications are exact unsigned 8x8.
.segment "ZEROPAGE"
factorA: .res 1
factorB: .res 1
product: .res 2
sqL: .res 2
sqH: .res 2
diffL: .res 2
diffH: .res 2
sumX: .res 3
stepLo: .res 2
stepHi: .res 2
stepTop: .res 2
gapMask: .res 2
motion: .res 1
irqTmp: .res 1
gqN: .res 1
hKeys2: .res 1
hNewKeys2: .res 1
courseP: .res 2
renderP: .res 2
cam: .res 3
camStep: .res 3
across: .res 2
signA: .res 1
halfT: .res 1
angle: .res 1
offset: .res 1
delta: .res 2
phase: .res 1
center: .res 2
nextX: .res 2
.segment "WBSS"
axisLo: .res 17
axisHi: .res 17
SPLIT_G1 = 16
SPLIT_G2 = 128
SPLIT_BAR = 112
