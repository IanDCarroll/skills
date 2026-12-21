---
name: multicam-resolve
description: Editing multicam recordings of live performances in DaVinci Resolve, with several cameras and a separate audio recorder. Use when syncing cameras to the recorder, matching levels, finishing the audio, coloring the angles, cutting the edit, changing many clips on a timeline at once, or coaching the user through a Resolve procedure.
metadata:
  status: ready
---

# multicam-resolve

A live performance recorded on several cameras, with the sound on a separate audio recorder, edited in DaVinci Resolve. Every procedure here can be done by hand in Resolve, so the skill depends on no tools. When the user's environment provides one, such as a scripting connection to Resolve, use it to read the project and, for automation, to make the change.

## Terms

Hero camera, back-of-house camera, house left and right, and recorder are defined in the media glossary. Read the first of these that exists:

1. [`../GLOSSARY.md`](../GLOSSARY.md), from this skill's folder with symlinks resolved: this repo's checkout, or a link `scripts/link-skills.sh` made into it.
2. Installed from a lock: take this skill's `source` and `commit` from the project's `skills-lock.json` and open `https://raw.githubusercontent.com/<source>/<commit>/skills/media/GLOSSARY.md`. Use that commit, never a branch, so the glossary matches the installed skill.

## Before you start

1. **The user's reference**: the user keeps their own reference for their setup: their cameras, recorder, track layout, delivery specs and clients. If their instructions name it, read it now; otherwise ask whether they have one. Read it alongside this skill: where the two differ for their setup, the reference wins.
2. **What you can see**: you cannot watch or listen to footage. Work from text, given by the user or read by a tool in their environment: timecodes, markers, clip and track names, an edit decision list, project settings, meter readings and exported stills. When a step needs a judgement by eye or ear, ask the user to make it and tell you what they saw or heard.
3. **The kind of ask**: name which kind it is before the first step.
   - **Coaching**: the user wants to learn a procedure by hand. Give one step at a time, say what it should look like when it worked, and wait for them to report before the next. Leave the doing to them, even where you could do it faster.
   - **Automation**: the user wants a highly repeatable part done for them, one they already know by hand. Automate it with a tool their environment provides, and only after they ask. When there is none, coach them through it instead. The rules under Safe batch changes apply in full.
   - When the kind is unclear, ask. A procedure that is new to the user is coaching until they say otherwise.

Done when you know whether a user reference exists, and can name the ask as coaching or automation.

## Sync cameras to the recorder

1. **Inventory**: list every clip per camera and per recorder take, in recording order. A camera that stopped and restarted (a card change, a battery, heat) has a clip for each run, and each one syncs on its own.
2. **Sync by waveform**: sync each camera clip to the recorder with Resolve's Auto Sync Audio, Based on Waveform, which matches the camera's scratch audio to the recorder's sound. A sharp sound near the start (a clap, a slate, a cue) gives the match something to find.
3. **Check both ends**: on a long recording a camera's clock and the recorder's clock drift apart. Have the user check sync near the start and near the end of each clip. If the end has slipped, split the clip at a quiet moment and sync each part.
4. **Check the far cameras**: this assumes the recorder sits near the stage, so its sound arrives with almost no delay. Sound reaches a back-of-house camera's microphone later than light reaches its lens, by one frame for every 11 m (36 ft) at 30 frames per second. Syncing that late scratch audio to the recorder moves the clip earlier, so its picture runs ahead of the sound by the same amount. Have the user check lips or a sharp visible action against the recorder on that angle, and slide the angle later by whole frames until it reads as in sync.
5. **Build the multicam clip**: only once every angle is in sync, make the multicam clip from the synced clips, with the recorder as its sound.

Done when every camera clip is in sync with the recorder at both its start and its end, the back-of-house angle included, as the user has confirmed.

## Match levels

1. **One reference moment**: pick a stretch where every source hears the same thing at a steady level, such as a line of dialogue or a held note.
2. **Bring each source to it**: have the user set each recorder channel's level so that the reference moment reads the same on the meter, before any processing. Every level change in this skill is clip or track gain on the timeline, so it stays visible and changeable in Resolve.

Done when, at the reference moment, every source reads the same on the meter.

## Finish the audio

Audio comes before color: finish this stage before you start on the angles' color.

1. **Learn the noise**: on a stretch where only the room is heard, with no dialogue or music, have the user run the Learn pass of Resolve's Noise Reduction on the recorder's tracks.
2. **Find the room's resonances**: have the user set one EQ band narrow and boosted high, and sweep it slowly across the frequencies. Where one frequency rings or booms louder than the rest, they cut it with a narrow band, then set the sweep band back.
3. **Compress gently**: a compressor with a soft knee and a low ratio evens out the loud and quiet passages. Have the user lower the ratio until they no longer hear it working.
4. **Limit the master**: a limiter on the master bus, its ceiling at the true-peak limit from the user's reference, so no peak clips.
5. **Listen twice**: have the user listen on studio headphones first, then on cheap earbuds, and tell you what stood out on each. Fix what they report and listen again.
6. **Ride the meter to the target**: the delivery loudness target is in the user's reference; if it is missing, ask. Have the user play it through with the loudness meter in view and ride the level, as gain on the timeline, so it lands on the target.

Done when the user has heard the whole recording on both headphones and earbuds without a problem, and the loudness meter reads the target.

## Color the angles

1. **Balance the hero camera first**: have the user balance the hero camera's white, exposure and contrast by the scopes. Every other angle is matched to it.
2. **Match each other angle to the hero**: one angle at a time, have the user match it to the hero camera by the scopes first, then by eye on the same moment, and tell you what still differs.
3. **Share one noise-reduction node**: put noise reduction in a node shared by every clip. Keep it off while working, since it slows playback, and turn it on before rendering.
4. **Share one look per lighting state**: give each lighting state of the show its own shared look, the blue-outs between scenes included. Each look reproduces the lighting as the audience saw it.

Applying a shared node or look to many clips is a batch change: follow Safe batch changes.

Done when every angle matches the hero camera by the scopes and by the user's eye, each lighting state has its shared look, and the shared noise-reduction node is on before rendering.

## Cut the edit

1. **Cut at lighting changes first**: a change of lighting state marks a change in the show, so place a cut at each one before any other cut.
2. **Then cut on motion**: within each stretch, change angle on a movement, such as an actor's cross, turn or entrance, so the cut hides in the motion.
3. **Reframe within the delivery resolution**: a reframe may crop into an angle only as far as its source still has a pixel for every pixel of the delivery resolution in the user's reference. A 3840-pixel-wide source delivered 1920 pixels wide can be cropped to half its width.

Done when every lighting change has its cut, the cuts between them fall on motion, and every reframed angle still has a source pixel for every delivered pixel.

## Safe batch changes

A batch change touches many clips at once: a gain change across a track, a sync offset across an angle, a look applied to every clip from one camera.

1. **Duplicate first**: make a duplicate of the timeline and make the change only on the duplicate. The original stays as it was.
2. **Explain before it runs**: tell the user which timeline, tracks and clips the change touches and how many, what each will be before and after, and how to undo it. Wait for their yes.
3. **Check after it runs**: have the user spot-check a few changed clips against the original, at the start, middle and end of the timeline.
4. **Keep the duplicate**: delete a duplicate only after the user confirms the change is right and asks for it.

Done when the user has seen the explanation, said yes, checked the result, and decided what happens to the duplicate.
