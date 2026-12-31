# Sound Design

Use for designing, sourcing, mixing, wiring or fixing sound effects and ambience. Sound confirms what the player did and warns about what matters next. Most moments need none. For contact timing start with [game feel](game-feel.md). For uploads and provenance use the [asset pipeline](asset-pipeline.md).

## Write the cue sheet

List the game events first, then keep the ones a player should notice without looking. Fill every column for each cue before searching for or generating audio:

| Column | What to write |
|---|---|
| Event | The exact trigger: animation contact, server confirmation or state change. Rewards and purchases sound after the server confirms. |
| Heard by | Own action: flat 2D on that client. Other players and world objects: 3D, with a range in studs. |
| Sound | What physically makes it: material, size, force, distance and room. Name its layers: attack, body, tail. |
| Length | Shorter than the gap before the next one. A hit three times a second has about 0.2 s. |
| Takes | 4 or more for anything repeated every few seconds, 2 or 3 for occasional cues, 1 for rare stingers, tuned notes and interface clicks. |
| Limit | Minimum gap, most voices at once, and who loses when the limit is reached. |
| Level | Its place in the order below. |
| Muted partner | The visual that carries the same message with sound off. |
| Source | Store asset, own recording or generator, with its rights. |

Pick one palette of materials for the game and hold every cue to it. The most frequent sound should be the smallest one.

## Get the takes

- **Project audio:** start with the approved library. Leave missing IDs empty and list the gaps.
- **Creator Store:** only when the user requests outside sourcing, follow [external asset review](asset-pipeline.md#external-asset-review). Search read-only by thing and action (`pebble impact`). Avoid clicking results that insert a `Sound`. Prefer variants from one pack.
- **Record or generate:** ask for one event per file. Give the cue sheet's material, size, distance, layers and length, then what to leave out: "one small pebble struck by a wooden mallet, close and dry, soft attack, 0.2 seconds, no ring, no music, no voice". Record the tool, plan terms and prompt.
- Audio taken from another game, film or video never ships, even as a layer or a placeholder.
- Prefer mono for 3D cues. Repeated cues also get small random changes, about ±5% speed and ±1.5 dB, and never the same take twice in a row. Keep tuned notes in key with the music.

## Measure and trim

Run these on each file. They find defects; they cannot tell you a sound is good.

```sh
# Integrated loudness (I) and true peak. Ignore I for files shorter than 0.4 s.
ffmpeg -hide_banner -nostats -i take.wav -af ebur128=peak=true:framelog=quiet -f null -
# Where the loudest moment lands, in seconds.
ffmpeg -v error -i take.wav -af "aresample=48000,asetnsamples=480,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.Peak_level:file=-" -f null - \
  | awk -F'[:=]' '/pts_time/{t=$NF} /Peak_level/&&$2!="-inf"&&(m==""||$2+0>m){m=$2+0;at=t} END{print at}'
# Phone check: compare mean_volume with and without the highpass.
ffmpeg -hide_banner -nostats -i take.wav -af volumedetect -f null -
ffmpeg -hide_banner -nostats -i take.wav -af highpass=f=300:p=2,volumedetect -f null -
```

| Reading | Meaning | Do |
|---|---|---|
| About -70 LUFS on a clip under 0.4 s | The clip is too short for the meter. It is not silent. | Judge it by its peak and by ear. |
| Loudest moment on a hit | Within about 0.03 s is on time and needs no trim. Later than that, the hit lands late by that much. | Trim a late one to just before the attack with a few ms of fade. Until then set `PlaybackRegion`. |
| Mean drops more than about 10 dB above 300 Hz | Most of it disappears on a phone speaker. | Layer a brighter attack or choose another take. Gain will not fix it. |
| Tail still loud at the last sample | It will click or sound cut. | Use a longer take or fade it. |

## Set levels

Balance by role and turn things down. Raising each file to its peak limit leaves no room for overlaps. Start here, then adjust by ear:

1. Warnings and rare rewards: the reference level.
2. The player's own actions: about 4 dB lower, and lower again the more often they repeat.
3. Other players' actions: about 10 dB lower.
4. Music: about 10 dB under the player's actions. Ambience sits below music.

Turn that order into numbers with `change = target - measured`, then `Volume = 10 ^ (change / 20)`. If the main action measures -20 LUFS and plays unchanged, music belongs near -30. A -14 LUFS track therefore needs -16 dB, or `Volume` 0.16. Compare clips under 0.4 s by true peak instead. Afterwards list the played level of every cue and check that the order still holds.

- Keep `Volume` at 1 or less; it accepts up to 10, and values above 1 amplify toward clipping.
- For the whole mix, record a few minutes of representative play and measure that recording. Roblox's audio guides give no loudness target. Sony's portable guideline is a reasonable start: about -18 LUFS with true peak at or under -1 dBTP. Streaming music's -14 is not a game target.
- Give players separate music and effects volume. Duck on its own node so it never overwrites their setting.

## Wire it in Roblox

Build new audio with `AudioPlayer`, `Wire` and the other audio objects. Roblox now discourages `Sound`, `SoundGroup` and `SoundEffect`; leave working legacy code alone unless asked.

```text
2D:  AudioPlayer -> bus -> AudioDeviceOutput
3D:  AudioPlayer -> AudioEmitter  ~world~  AudioListener -> bus -> AudioDeviceOutput
```

**3D needs a listener.** Without one an emitter is silent while `IsPlaying` stays true. Set `SoundService.DefaultListenerLocation` in Studio or the project file, because game scripts cannot write it. Choose `None` and wire your own listener as below when 3D sound should follow the effects slider and limiter. `Camera` or `Character` is quicker, but the engine wires that listener straight to its own output and skips both. Using your own listener alongside the engine's plays the world twice. The emitter's parent must be a part, model, attachment or camera.

Audio objects take their input on a pin named `Input`. `AudioCompressor` also has `Sidechain`. This client setup gives each group its own fader, dips music under important cues and catches stray peaks:

```luau
--!strict
local SoundService = game:GetService("SoundService")

local function add<T>(instance: T & Instance, name: string): T
	instance.Name = name
	instance.Parent = SoundService
	return instance
end

local function wire(source: Instance, target: Instance, pin: string?)
	local connection = Instance.new("Wire")
	connection.SourceInstance = source
	connection.TargetInstance = target
	connection.TargetName = pin or "Input"
	connection.Parent = target
end

local output = add(Instance.new("AudioDeviceOutput"), "Output")
local limiter = add(Instance.new("AudioLimiter"), "Limiter") -- safety net, not the mixer
limiter.MaxLevel = -1

local music = add(Instance.new("AudioFader"), "Music") -- the player's music slider
local duck = add(Instance.new("AudioCompressor"), "MusicDuck")
local effects = add(Instance.new("AudioFader"), "Effects") -- the player's effects slider
local important = add(Instance.new("AudioFader"), "Important") -- cues that dip the music

-- Starting values. If the music pumps, lengthen Release or lower Ratio.
duck.Threshold = -30
duck.Ratio = 8
duck.Attack = 0.01
duck.Release = 0.4

wire(music, duck)
wire(important, duck, "Sidechain") -- heard by the compressor, not mixed into the music
wire(duck, limiter)
wire(important, effects)
wire(effects, limiter)
wire(limiter, output)

-- Only when DefaultListenerLocation is None.
local listener = Instance.new("AudioListener")
listener.Parent = workspace.CurrentCamera
wire(listener, effects)

-- One 2D take. For 3D, wire the player to an AudioEmitter instead of the bus.
local coin = add(Instance.new("AudioPlayer"), "Coin")
coin.Asset = "" -- "rbxassetid://..." from the cue sheet; AssetId is the old name
wire(coin, effects)
```

Existing music has to pass through this graph to be dipped. Rewire an `AudioPlayer` from its output to `music`. For a legacy `Sound`, put it in its own `SoundGroup` and tween that group's `Volume` down and back around important cues. If you cannot see how the music is built, support both and say which one to connect.

- Set each emitter's falloff with `SetDistanceAttenuation({ [0] = 1, [15] = 1, [60] = 0 })`. The default curve carries much further than most effects should.
- Trigger cosmetic sound on each client from the event it already sees. `Play()` on the server replicates and adds network delay.
- Create one `AudioPlayer` per take at startup and choose between them when the cue fires. Assigning `Asset` starts a load, so changing it at play time makes the sound late or silent. Check `IsReady`, and set `TimePosition = 0` before replaying.
- Size limits from the busiest real moment, serve near sources first and never drop the player's own cue.
- Fade ambience between areas. Add occasional one-shots at random intervals so the loop does not show.

## Fix a symptom

Check these on a player's client in the published game, not only in Studio.

| Symptom | Likely cause | Confirm, then fix |
|---|---|---|
| Works for the uploader, silent for others | The game lacks permission for the audio, or it is still in moderation | Check load errors and `IsReady` on another account. Report missing access. Explain permanent effects and require [explicit approval](studio-mcp.md#safety-boundaries) for the exact asset and experience before granting access. Never switch to Open Use to fix playback. |
| 3D silent, 2D fine | No listener, or its `AudioInteractionGroup` differs | `emitter:GetInteractingListeners()` is empty. Set up the listener. |
| `IsPlaying` true, nothing heard | Missing `Wire`, or a fader at 0 | Follow the wires to the output. |
| Late by the same amount every time | Quiet lead-in inside the file | Measure the loudest moment, or use `GetWaveformAsync`. Trim it. |
| Late only the first time, or by a varying amount | Still loading, or started by the server | Log `IsReady` and which side calls `Play()`. Preload, or play it on the client. |
| Own cue pans as the camera turns | It plays through an emitter | Wire it straight to the 2D bus. |
| Distorts when busy | `Volume` above 1, or stacked copies | Count plays per event. Play one per event, lower it and cap voices. |

A trimmed file is a new asset. Recheck its permissions and obtain approval for any new grant.

## Before calling it done

Report each of these as passed, failed or untested:

1. Every cue has a loading asset with recorded rights. List empty slots by name.
2. A second account hears every cue in the published game.
3. With the music playing, the busiest real moment stays clear on a phone speaker, and again on headphones.
4. The most repeated cue survives five minutes of play without becoming tiring.
5. With sound off, every important event still reads.
6. A person has listened. If you cannot hear audio, say the takes were chosen from measurements and name who still needs to listen. Until then sound is designed or wired, not finished.

## Sources

- Roblox: [audio objects](https://create.roblox.com/docs/audio/objects), [effects](https://create.roblox.com/docs/audio/effects), [audio assets and import limits](https://create.roblox.com/docs/audio/assets), [asset privacy](https://create.roblox.com/docs/projects/assets/privacy), [AudioPlayer](https://create.roblox.com/docs/reference/engine/classes/AudioPlayer) and [AudioCompressor](https://create.roblox.com/docs/reference/engine/classes/AudioCompressor).
- Loudness: [Sony ASWG-R001](https://gameaudiopodcast.com/ASWG-R001.pdf).
- Approach informed by [audio-design](https://github.com/gamedev-skills/awesome-gamedev-agent-skills) (Apache-2.0), [roblox-audio](https://github.com/TabooHarmony/roblox-brain) (MIT) and [sound-design-foley](https://github.com/calesthio/generative-media-skills) (MIT).
