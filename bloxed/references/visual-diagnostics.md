# Visual diagnostics for playable scenes

Start at the point where a player makes a decision. Name the symptom and what would disprove your explanation. A beautiful editor view can hide a blocked turn. For a still image or a film, use the requested framing and judge only what that medium shows.

## Five views

Keep the build, route, avatar, camera mode, field of view, viewport, lighting, graphics settings and seed with the comparison. Reproduce these on the next build and flag any difference. Use the game's camera and authorized window captures. If a view is unavailable, name the missing evidence.

| View | What to inspect |
|---|---|
| Decision | At the last point where the player can still choose, can they distinguish the destination from the scenery? Compare at actual play size. |
| Contact | Step through approach, touch and release. Check the visible surface against feet, hands, wheels, tool grips or the collision boundary. |
| Return | Turn around after crossing. Check the way back, the rear silhouette, missing faces and landmarks. |
| Awkward angle | Take a plausible detour. Hug the jamb, back the camera into a corner or look up under a ledge. Check clipping and occlusion. |
| Moving pass | Traverse at normal speed without cuts. Miss the turn or interrupt the action, then recover. Mark the first bad frame or event and its position. |

For a generated model, keep one permitted view out of the generation inputs when possible. Compare the result from that angle before tuning it. Check silhouette, proportions and one asymmetric detail. Once used for correction, that view becomes a regression case. With only one source view, label guesses about hidden geometry and inspect them from a new angle. A generated reverse view can guide modeling but cannot independently verify the hidden side.

## Pick one test

| Symptom | Isolate the cause | Compare on the same route |
|---|---|---|
| Town looks miniature | Put the actual avatar beside a door. Match horizon and foreground coverage before resizing geometry. Disable focus blur for one pass. | Eye height, threshold clearance and apparent speed |
| Building vanishes at distance | Shrink both views to player size. Compare roofline, large openings and gaps before small props. | Which outline disappears first |
| Repeated street or flat landscape | Strafe past a nearby post. Separate the middle silhouettes from the distant ridge or vary one roofline. | Relative motion and recognition from the return route |
| Exit gets missed | Mark the last useful turn. Remove a competing highlight or move one obstruction. | First visible position, wrong turns and recovery on a fresh approach |
| Character slides or floats | Check the plain rig and dressed rig at equal speed. Track one planted foot relative to its support. Test start, reversal, step and stop. | Drift during stance and the frame it starts |
| Grip or vehicle breaks contact | Compare attachment and moving support in the same frame. Interrupt before and after contact. Disable decorative sway once. | Gap at the hand or wheel and control after release |
| Decal flickers | Move at a grazing angle. Hide the overlay and [check the GLB](gameplay-checks.md#inspect-a-model) for overlapping faces. | First stripe, camera distance and patch luminance |
| Face disappears or looks hollow | Inspect winding and normals from both sides under a moving light. | Which side disappears and where the highlight travels |
| Texture stretches or bleeds | Use a checker grid. Replace atlas neighbours with contrasting colors and repeat at a smaller size. | Grid proportions, seam location and gutter width |
| Distant pattern shimmers | Compare a plain material, a lower frequency pattern and a fixed view. | First distance where the pattern breaks up in motion |
| Landmark pops or reloads | [Pace across one boundary](gameplay-checks.md#inspect-a-camera-pass) with the same field of view. | Silhouette area, load count, detail changes and required visibility |
| Surface reads as plastic | Compare wet and dry samples under the same light. Change one material property or the reflected surroundings. | Highlight movement at grazing angles on target graphics settings |
| Transition [sounds empty](sound-design.md) | Mute the score, cross the boundary both ways, stop, then repeat. Isolate the emitter and room ambience. | Where sound changes, duplicate triggers, tails and whether the cue also reads muted |
| Turn hitches | Separate cold entry from repeated runs. Profile the same turn with one suspect group disabled in a test copy. | Device, scene, median and p95 frame time, worst hitch and corresponding frame |

For a moving surface, track a recognizable mark in the part’s local coordinates through a turn. Check that the part actually moved and the mark stayed visible. A stationary test or an occluded mark cannot establish that a texture, grip or attached prop stayed in place.

Keep the before view and the failed attempt. Change one cause and rerun the relevant views. For a dressed route, replay the original greybox inputs and an alternate route. Report any tradeoff, such as a clearer landmark that now blocks the return camera. A better still alone cannot clear a traversal failure.
