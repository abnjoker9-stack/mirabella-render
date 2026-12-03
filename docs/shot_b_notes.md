# Shot B notes (frames 150-419) — how to match it

Script that builds everything: `scripts/shotb_anim.py` in repo abnjoker9-stack/mirabella-render (local copy:
/workspace/work/mirabella/repo/scripts/shotb_anim.py). It runs on the unmodified v2 blend and sets everything up procedurally,
so shots A/C can import or copy its functions to get exactly the same pieces.
Camera: `Cam_Mira_Front34`, completely static for 150-419 (no push-in). Render as render_hq.py (Cycles, adaptive 0.01, OIDN,
CPU) + 64 spp, motion blur on, shutter 0.5, 30 fps, lawn density unchanged (1.0), colour management as saved.

## Roof reveal parameter r (the shared rule)
- Heights are plot/world z with the roof NOT lifted (MIRA_Roof_LIFT at its rest position (0, 6.2, 2.75)).
- **Z0 = 2.595** (lowest point of Mira_RoofTiles_Front/Back = eaves, r = 0), **Z1 = 4.62** (highest tile point = ridge, r = 1).
- **Cut height z_cut(r) = Z0 + r * (Z1 - Z0)**. At r = 0.4: z_cut = 3.405.
- **Tiles: visibility per tile ROW** (never cut through a tile). Mira_RoofTiles_Front and _Back were split into loose parts
  (tiles), the tiles clustered into rows by island-centre z (gap 0.04 m), one object per row (`B_TilesFront_<i>`, `B_TilesBack_<i>`,
  same matrix_world and parent as the source so the object-space texture does not shift). A row is shown iff
  h = (row centre z - Z0) / (Z1 - Z0) <= r. The original tile objects stay hidden.
  15 rows per side, identical front and back, centre z / h:
  1: 2.689/0.046, 2: 2.820/0.111, 3: 2.951/0.176, 4: 3.082/0.241, 5: 3.214/0.306, 6: 3.345/0.370 | 7: 3.476/0.435,
  8: 3.607/0.500, 9: 3.739/0.565, 10: 3.870/0.630, 11: 4.001/0.694, 12: 4.132/0.759, 13: 4.263/0.824, 14: 4.395/0.889, 15: 4.526/0.954.
  At r = 0.4 rows 1-6 (both sides) are visible, rows 7-15 hidden.
- **Everything continuous in the roof: boolean cut.** Mira_Roof_Front, Mira_Roof_Back (slabs), Mira_Gable_L/R,
  Mira_Fascia_+1+1/+1-1/-1+1/-1-1, Mira_EaveBoard_+1/-1 and Mira_Roof_RidgeCap each get a BOOLEAN modifier (INTERSECT, EXACT,
  added last in the stack) with one shared box cutter `B_RoofCut` spanning x -6..6, y 0..13, z (z_cut - 12)..z_cut.
  The cutter is hidden from render; its z is keyed with CONSTANT interpolation so r steps when a row lands.
- Chimney (Mira_Chimney, _Cap, _CurlPipe) is NOT part of r; it is placed whole in shot B and stays at its rest position.
- Bow (MIRA_Bow + loops/knot + Mira_Bow_Tail±1) and the sign (Mira_Sign_Board/PostL/PostR/Text) are hidden for all of shot B.

## Chimney support (important for shot A)
With the roof at r = 0.4 the chimney base (z 3.70) would float above the unfinished back slope. Shot B adds
`B_ChimneyStack`: a box in the chimney material (Mira_PlasterWhite, bevel 0.01), x 1.79..2.31, y 6.89..7.41, z 1.80..3.80,
parented with the chimney. From Front34 its bottom is hidden behind the front wall/front roof, so the chimney reads as rising out of
the house. Once the back slope covers the whole chimney footprint (r >= ~0.8; the slope meets the chimney between z 3.81 at its back face and 4.19 at its front face) the stack is inside the attic and invisible from outside.
Shot A should keep it visible from 420 at least until r >= 0.8 (hiding it after that is invisible). Shot C: hide it (or it hangs
under the roof when the roof is lifted).

## State at frame 419 (= start of shot A at 420)
- Visible: foundation, wood floor, walls + white corners (as 8 row slices `B_WallRow<k>` / `B_CornerRow<k>_<i>`, identical
  geometry to Mira_Walls_PinkPlaster and Mira_Corner_*), Mira_WallCap_WhiteTrim, all 5 windows, door group (incl. step, studs,
  knob), both flower boxes with flowers, chimney + B_ChimneyStack, roof at r = 0.4 exactly (tile rows 1-6 both sides, slabs/gables/
  fascia/eave boards cut at z 3.405). All animation settled (scale 1, no offsets) from frame 406 on.
- Interior furniture (collection Mira_Interior) is visible from frame 275 (when the wall cap lands) onward; Mirabella
  (collection Mira_Character, Mira_Char_*) and both cats (Mira_Cat*) are hidden for the whole shot.
- No bow, no sign.
- Tweezers: tips at (0.60, 4.208, 11.127) world, i.e. just above the top edge of frame (tips at camera-NDC y = 1.03), open 4°.

## Tweezers (common spec, as built)
Two arms, each 1.2 m long, 0.06 m wide at the top tapering to 0.015 m at the tip, 0.03 m thick, inner edges meeting at x = 0
when closed, plus a joint block 0.12 x 0.03 x 0.04 m at the top; bevel 0.004 m (arms). Material Principled base #FF8FB3
(linear 1.0, 0.275, 0.451), metallic 0.3, roughness 0.25. Root empty `TWEEZERS` at the joint; tips 1.2 m below it; arms open
by rotating ±angle/2 about local Y; root rotated about Z by the Front34 camera's Z rotation (0.0745 rad) so the opening faces the camera.

## Timing (hits.csv)
164 foundation, 176 floor, wall rows 190/205/218/230/241/251/260/268, 275 wall cap, windows 282/287/292/296/299, 303 door,
308/311 flower boxes, 321 chimney, 328 eave boards (r = 0), tile rows 334/340/346/351/355/359 (r = 0.4 from 359),
setback: 365 top front row (row 6) starts slipping 0.70 m down the slope, 380 tweezers catch it, 402 it clicks back into place.
Note: the hits.csv line for 359 says "r=0.370" (the row's own h); r is set to exactly 0.4 at that same frame.
