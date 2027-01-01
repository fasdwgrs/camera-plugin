KINEFORGE CAMERA MANAGER — experimental 0.1.1 — bundled Windows build
========================================
A local input plugin + separately launched camera companion for Windows 10/11 x64.
Built for the KineForge Studio v0.3.x plugin protocol.

IMPORTANT: This is an experimental Windows build. The automated build compiles
the bridge and packages Python, dependencies and the pose model. The executable
is smoke-tested during packaging, but physical cameras, SteamVR, KineForge and
VRChat need to be tested on your PC.
Do not use this as your only tracking solution until you have tested it.

WHAT IT DOES
- Up to 3 locally available camera feeds (USB webcams, Camo, OBS or other virtual
  devices IF Windows DirectShow/Media Foundation/OpenCV can open them).
- Manual focus and autofocus controls (driver permitting); saved camera settings.
- Independent camera alignment based on live headset/controller poses.
- Confidence-gated fusion of visible body positions; conflicting views are ignored.
- A preview-only mode and an explicit switch before injecting body observations.
- Position-only hips, feet and ankles by default; optional chest and knees.
- Video stays in memory on your PC. No video recording, cloud or external telemetry.
- Body tracking ONLY: Baballonia mouth tracking is not included in this version.
  If the same physical camera cannot be opened by two apps, use separate cameras.

BEFORE STARTING
Keep your original KineForge installation. Use SteamVR PCVR (Steam Link is fine).
No separate Python installation or compiler is needed.

INSTALL (once)
1. Extract ALL files to a normal folder, e.g. Documents\CameraManager.
2. In KineForge, open Extensions -> Open plugins folder.
3. Copy the CameraManagerExperimental folder from the extracted package into
   that plugins folder. Do not replace any unrelated plugin.
4. In Extensions click Rescan. Click the new Camera Manager plugin, grant
   pose.read, observations.submit, and log.write, then Start.
5. Double-click Start-Camera-Manager.cmd from the EXTRACTED folder (not the plugin
   folder). The GUI should open. Keep the entire CameraManager folder and its
   _internal directory together. Windows may warn about unsigned software.

FIRST TEST — just your LifeCam
1. Close OBS and Windows Camera. Stop KineForge's built-in Camera Tracking and
   turn off Use camera data in tracking to avoid conflicting observations.
   Keep headset/controller tracking and your usual VRChat OSC output active.
2. Run the plugin and companion. Check the companion says Connected and LIVE.
3. In camera 1 choose index 0 / DirectShow. Use Find cameras if necessary
   (stop all cameras first). Try Media Foundation if a camera is not detected.
4. Start camera 1. Stand where you normally play. The preview should show you.
   Autofocus is unchecked for camera 1 by default. Adjust the focus slider then
   Apply focus, until you are sharp. The slider is in driver-specific units.
   A successful driver call isn't proof the lens really changed. If your camera
   refuses the setting, do not repeatedly force it; send the error/status.
5. Keep your entire body visible. Choose Align on that camera, put on the headset
   and move both controllers slowly in different directions while they are in view.
   Three seconds to prepare, eight seconds to sample. A successful alignment
   reports <=12cm residual; if rejected, improve visibility and try again.
6. Look at the preview and test with an ordinary avatar. Enable Send body tracking
   to KineForge only after a successful alignment. Leave knees/chest off initially.
   Recalibrate your VRChat FBT standing, then check sitting and walking.
7. If anything appears offset or jerky, disable Send body tracking immediately.
   Stopping or closing the companion stops new observations. KineForge's built-in
   dropout handling should fall back to estimation.

ADD IPHONE / IPAD
1. Open Camo Studio or a different free virtual-camera app and pair your device.
2. Check that its video works before trying it in Camera Manager. Camo's standard
   virtual output is one feed; two phones may require separate camera apps.
3. Select another available camera index in the companion and Start.
   A capture library can enumerate the same hardware differently across
   DirectShow and Media Foundation. Verify each preview shows a DIFFERENT camera.
   OBS is optional, not necessary; it can lock the LifeCam and its virtual
   camera is one output only. Do not use side-by-side composite views.
4. Align each camera from its own angle. Re-enable body tracking after alignment.
   Every camera is recalibrated after restart or physical repositioning.
   Begin with 640x480; if the PC is overloaded, stop additional cameras.

TECHNICAL LIMITATIONS
The official plugin broker supports generic tracker/IMU observations, not the
native Camera source. This plugin sends POSITION ONLY, no fabricated rotations,
using source=tracker because the API requires it. KineForge may therefore weight
these like physical trackers. Do not combine this experiment with real trackers
or built-in camera data for the same joints. It is not equivalent to a native
multi-camera feature. Camera estimates may be inaccurate, especially when legs
or headset landmarks are hidden. There is no true depth sensor or camera
synchronization; approximate time gating and a 25cm cross-view disagreement
filter are used. Calibration may fail if the headset hides eye landmarks or
controller recognition is poor. Camera alignment is intentionally not saved.
Tracking falls back when views go stale; the actual KineForge recovery behavior
must be confirmed on your system. No support is promised for specific virtual
camera drivers. Autofocus may be unavailable or reset by the driver.
The plugin connects via documented broker named pipe; the companion talks to
the bridge on 127.0.0.1:19481 only, with a per-launch random token in local app
data. KineForge's 256MB plugin limit is why inference is outside the plugin.
This does not modify VRChat itself or inject into its process.

REMOVE
Stop the companion, stop the plugin from Extensions, then remove only the
CameraManagerExperimental plugin folder. Delete this extracted folder if you
want to remove its dependencies and saved camera settings. Your existing
KineForge settings remain untouched. You may also delete the CameraManager
token folder in %LOCALAPPDATA%\KineForgeCameraManager after stopping the plugin.

SOURCE / PROTOCOL
https://github.com/foulfoxhacks/KineForge-Studio/blob/main/docs/plugins.md
https://github.com/foulfoxhacks/KineForge-Studio/blob/main/inputs/camera/camera_input.cpp
https://github.com/foulfoxhacks/KineForge-Studio/blob/main/docs/camera.md
https://developers.google.com/mediapipe/solutions/vision/pose_landmarker
