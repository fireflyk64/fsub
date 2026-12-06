@voices /home/sandbox/dev/fsub/makingfsub/video/voice
@air 0.12 0.22
@out ~/Videos/fsub/fsub-how-it-works.mp4
@describe "F-Sub: a hover racer with real 90-degree corners at 60 pictures a second on the Game Boy Color, and how it works: per-line scroll registers, a ground picture that is a lookup table, and every road picture precomputed into an 8 MB cartridge."
@describe "Play it: https://fireflyk64.github.io/fsub/  ·  Write-up: https://fireflyk64.github.io/makingfsub/"

# F-Sub: the video
#
# Read each beat as one paragraph, a breath between beats. {cues} are not said: they time the picture.
# The race is one replay of one planned race (race.cjs): lap 1 in grey (COLOUR OFF), then the same frames in colour.
# Directives (build.py):
#   @race [paint=grey|fade|colour] [until=go|lap2|lap3|flag|flag+S] [call=...]  the race, carrying on from the last race beat
#         [from=EVENT[+-S] [at={cue}]] [speed=K] [loop=S]   or from a moment (landing on a cue), slowed, looped
#   @still FILE [VIEW@T ...]   a figure (img/ of the write-up, or figs/ made for the video); VIEW is x0,y0,x1,y1 in its
#                              pixels or `all`; T a fraction of the beat, or a {cue} name
#   @gif FILE [fit=beat|own]   an animated figure, its frames spread over the beat (fit=beat) or at its own speed
#   @clip FILE [loop=1]        a video (the write-up's, or figs/ made for the video), looped if it is made to
#   @card "TITLE" "SUBTITLE"   a title card;  @chapter "TITLE": the corner tag from here on

## The race

### cold
@race paint=grey until=go+1.2
@chapter "F-Sub"
@min 4
+ This is a Game Boy. An eight-bit CPU, no 3D hardware, and a screen of a hundred and sixty by a hundred and forty-four.

### intro
@race paint=grey
+ And this is F-Sub: a hover racer with real corners. The road actually turns. A ninety-degree bend runs off the side of the screen, the skyline swings round, and seven rivals race you for every place. A new road picture, every frame, sixty times a second.
+ Stay to the end and you'll know exactly how it's done, and how to do it on your own hardware.

### lap1
@race paint=grey until=lap2

### colour
@race paint=fade until=lap2+6
+ {fade}And on the Game Boy Color, the same race is in color.

### laps
@race paint=colour until=flag+5
@caption

## How it works

### trick
@card "HOW IT WORKS" "one picture, eighty scanlines, three registers"
@chapter "How it works"
+ Here's the whole trick. Video memory holds one picture that never changes. On every scanline, the game picks which row of that picture to show, and where.

### proto
@still img/tilemap.png all@0 0,40,780,480@0.45
@chapter "The Prototype"
+ My first version, the F-Sub Prototype, did half of that. One picture of a straight road. {slide}On every line, an interrupt slides it sideways with SCX and swaps the palette, so the stripes rush by.

### proto-scan
@gif img/scan.gif fit=beat
+ The road can bend, but the car never really turns. A hairpin is just a long, lazy curve.

### scy
@still img/f2-ground.png all@0 0,60,770,400@{narrow}
@chapter "One more register: SCY"
+ The Color version adds one more register: SCY, the vertical scroll. Now the picture is a lookup table. Every row is the road at one depth, so every row is a different width. {narrow}Row zero is two pixels wide. {wide}Row one-oh-three, a hundred and sixty-eight. {pick}SCY picks the row with the right width. SCX slides it into place.

### whatif
@still img/f2-whatif.png all@0 0,0,495,344@0.1 495,0,990,344@{both}
+ Here's why that matters. Point the car thirty-seven degrees off the road. With SCX alone, the road comes apart. {both}With SCY as well, every line borrows a road of exactly the width it needs.

### blinds
@still img/f2-blinds.png all@0
+ Near the horizon, lines borrow the widest rows in the picture. That band is the corner, crossing the screen.

### scan
@gif img/f2-scan.gif fit=beat
@chapter "One frame, line by line"
+ Here's one frame, a line at a time. At the end of each line, in HBlank, an interrupt reads a three-byte record: a flag, SCY and SCX. {flag}If the flag isn't zero, it's the address of two new colours, and they go into the palette first.
+ That costs fifty to ninety-three of the two hundred and twenty-eight cycles in a double-speed line. The interrupt never decides anything. It only copies.

### vram
@still figs/v-tiles.png all@0 0,700,1800,940@{banks} all@{only}
@chapter "Video memory"
+ The sky and the course map come from a second tile map, with one scroll each. {flip}At line fifty-five the interrupt flips LCDC over to the ground. {banks}The Color has two banks of tiles, and each tile's attribute picks its bank and its palette. {only}During the race, the only tiles that change are the status bar and the dots on the map.

### liveries
@still figs/v-liveries.png all@0 0,560,1800,940@{hours}
+ Every rival is the same car, drawn at four sizes. Each gets its own sprite palette: its livery. {lean}A turning car drops half of its sprite by a pixel. {hours}And the time of day, from morning to evening, is just another set of palettes.

### rivals
@race paint=colour from=lap2+14 speed=0.5
+ The rivals aren't projected either. A rival's distance ahead picks its ground line, and it sits its share of the way between the road's two edges on that line. So a rival can never float off the road.

### first
@still img/f2-quads.png all@0
@chapter "The first Color version"
+ So who works out the rows? My first Color version did it live. It walked the course ahead, projected the road's edges at each vertex, and filled the four-sided pieces in between.
+ That cost about thirty thousand cycles a picture.

### versus
@clip img/f2-versus.mp4
+ So it ran at thirty frames a second, the far road flickered, and the car had to stay within forty-nine degrees of the road. Left: that version. Right: today's. Same driver, same corner.

### rom
@clip figs/v-sweep.mp4 loop=1
@chapter "Every road picture in ROM"
+ So I started over, with one idea: ROM is cheap. A road picture depends on three things: how far along the lap you are, how far across, and which way you're facing. {shear}Moving sideways turns out to be an exact shear of the picture, so that one drops out.
+ That leaves two. Every sixteen units along the lap, and every three point seven five degrees of heading, Python renders the road offline. Twenty-nine headings per spot.

### outline
@still img/f2-outline.png all@0 150,140,1320,680@0.3
+ Each picture is stored as an outline: two chains of vertices, one for each edge. A vertex is a line and an x, two bytes. {count}Twelve vertices, twenty-eight bytes, and straight lines in between.
+ About thirty thousand outlines a track. Four tracks come to three point six megabytes, and that pushes the cartridge to eight: the biggest MBC5 there is.

### pipeline
@still img/f2-pipeline.png 0,0,600,240@0 600,0,1176,240@{turn} 0,240,600,480@{slide} 600,240,1176,480@{walk} 0,480,600,726@{walk2} 600,480,1176,726@{final} all@{end}
@chapter "From a stored picture to this frame"
+ Every frame, the game takes the nearest stored outline and bends it into place with table lookups. {fwd}Forward: how far past the stored spot you are; each vertex's new line comes from a table. {turn}Turn: the heading left over inside its cell, another table.
+ {slide}Slide: your place across the road, a shear, one add per line. {walk}Walk: join the vertices into a left and a right edge on all eighty lines, {walk2}integers only. {final}Finalize: one lookup by width gives SCY, one more gives SCX. {end}No division, no trig, sixty times a second.

### state
@still img/f2-state.png all@0
+ What makes that exact is how the car is stored: in the picture's own terms. Distance along the lap, offset across, heading against the road. The stored camera and the car's camera differ only by that sideways shift.

### jump
@race paint=colour from=jump-0.3 at={fly}
+ For the jump, I had a bot drive SNES F-Zero to Mute City's jump plate, took a save state, and flew it again and again with different buttons held. {fly}Nose up floats, nose down dives, and a flat landing bounces. F-Sub flies the same curve, in Game Boy units.

### budget
@still img/f2-frametime.png all@0 560,40,1132,678@0.35
@chapter "The frame's budget"
+ Here's the heaviest frame out of three hundred. Each row is a scanline; left to right is time. {orange}Orange is the line interrupt. The road, the rivals, the driving and the music all fit in the gaps.

### dmg
@race rom=dmg from=go-1
@chapter "And the original Game Boy"
+ It even runs on the original Game Boy, with half the CPU. A new road every second frame, thirty a second. A timer interrupt scrolls the ground two lines at a time, and the tiles are merged to fit its smaller video memory. Same tracks, same seven rivals.

### end
@card "fireflyk64.github.io/fsub" "the write-up: fireflyk64.github.io/makingfsub"
@min 6
+ Play it in your browser at fireflyk64 dot github dot io slash fsub. The write-up, the generator and the reference renderer are all there. Try it on your own hardware.
