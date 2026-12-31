// swift scripts/studio-background.swift --session PLACE   (disposable MCP test)
// swift scripts/studio-background.swift PLACE [RUNNER OUTPUT]
// Launch Services keeps a new editor inactive even when the caller has focus.
// Unlike "open -W", it gives us the editor's PID and lets us observe its exit.
import AppKit

func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(1)
}

let args = CommandLine.arguments
let session = args.dropFirst().first == "--session"
guard session ? args.count == 3 : (args.count == 2 || args.count == 4) else {
    fail("Expected --session PLACE or PLACE [RUNNER OUTPUT].")
}
let files = FileManager.default
let place = URL(fileURLWithPath: args[session ? 2 : 1]).standardizedFileURL
guard ["rbxl", "rbxlx"].contains(place.pathExtension.lowercased()), files.isReadableFile(atPath: place.path),
      (try? place.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile) == true else {
    fail("Expected a readable local place.")
}
let path = ProcessInfo.processInfo.environment["ROBLOX_STUDIO"] ?? "/Applications/RobloxStudio.app/Contents/MacOS/RobloxStudio"
let executable = URL(fileURLWithPath: path)
let bundle = executable.deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
guard Bundle(url: bundle)?.executableURL?.standardizedFileURL == executable.standardizedFileURL else {
    fail("Expected the main executable of a Studio app bundle.")
}

let config = NSWorkspace.OpenConfiguration()
config.activates = false
config.hides = true
config.createsNewApplicationInstance = true
config.promptsUserIfNeeded = false
let capture = args.count == 4
let run = UUID().uuidString
let work = files.temporaryDirectory.appendingPathComponent("bloxed-" + run)
let output = work.appendingPathComponent("studio.log")
let copy = work.appendingPathComponent(session ? "Bloxed-\(run).\(place.pathExtension)" : place.lastPathComponent)

// Only the Edit model in this disposable Studio has the matching event.
// Returning from RunScript lets Studio itself exit, including its start page.
let finishName = "BloxedFinish_" + run
let hold = """
local finish = Instance.new("BindableEvent")
finish.Name = "\(finishName)"
finish.Archivable = false
finish.Parent = game:GetService("ServerStorage")
finish.Event:Wait()
finish:Destroy()
task.wait(0.5)
"""
let finish = """
assert(game:GetService("RunService"):IsEdit(), "Stop play first")
local finish = game:GetService("ServerStorage"):FindFirstChild("\(finishName)")
assert(finish and finish:IsA("BindableEvent") and not finish.Archivable, "Wrong Studio session")
finish:Fire()
return "Exit requested"
"""
if capture || session {
    // Launch Services does not give Studio the caller's Documents access.
    let runner = work.appendingPathComponent("run.luau")
    do {
        try files.createDirectory(at: work, withIntermediateDirectories: false, attributes: [.posixPermissions: 0o700])
        try files.copyItem(at: place, to: copy)
        if session {
            try hold.write(to: runner, atomically: true, encoding: .utf8)
            try finish.write(to: work.appendingPathComponent("finish.luau"), atomically: true, encoding: .utf8)
        } else {
            try files.copyItem(at: URL(fileURLWithPath: args[2]), to: runner)
        }
    } catch {
        try? files.removeItem(at: work)
        fail(error.localizedDescription)
    }
    config.arguments = ["--background", "--localPlaceFile", copy.path, "--task", "RunScript",
                        "--runScriptFile", runner.path, "--outputFile", output.path, "--quitAfterExecution"]
} else {
    config.arguments = ["--background", "--localPlaceFile", place.path, "--task", "EditFile"]
}

// Studio is a child of launchd, so waitpid() cannot collect its exit status.
func waitForStudio(_ pid: pid_t) -> Int32 {
    let queue = kqueue()
    guard queue >= 0 else { fail(String(cString: strerror(errno))) }
    var watch = kevent(ident: UInt(pid), filter: Int16(EVFILT_PROC), flags: UInt16(EV_ADD | EV_ONESHOT),
                       fflags: NOTE_EXIT | UInt32(NOTE_EXITSTATUS), data: 0, udata: nil)
    var event = kevent()
    guard kevent(queue, &watch, 1, nil, 0, nil) == 0 else { fail(String(cString: strerror(errno))) }
    while kevent(queue, nil, 0, &event, 1, nil) < 0 {
        if errno != EINTR { fail(String(cString: strerror(errno))) }
    }
    guard event.fflags & UInt32(NOTE_EXITSTATUS) != 0 else { fail("Missing Studio exit status.") }
    let signal = event.data & 0x7f
    return Int32(signal == 0 ? (event.data >> 8) & 0xff : 128 + signal)
}

NSWorkspace.shared.openApplication(at: bundle, configuration: config) { app, error in
    guard let app else {
        if capture || session { try? files.removeItem(at: work) }
        fail(error?.localizedDescription ?? "Could not launch Studio.")
    }
    print(app.processIdentifier)
    if session {
        print("Disposable copy \(copy.path)")
        print("Stop play first. Run this in Edit via execute_luau to exit without saving the copy:")
        print(finish)
    }
    fflush(stdout)
    if !capture && !session { exit(0) }

    let code = waitForStudio(app.processIdentifier)
    do {
        if capture && files.fileExists(atPath: output.path) {
            try files.copyItem(at: output, to: URL(fileURLWithPath: args[3]))
        }
        try files.removeItem(at: work)
        if session { print("Studio \(app.processIdentifier) exited with status \(code). Removed the disposable copy.") }
    } catch {
        fail("Check \(work.path). \(error.localizedDescription)")
    }
    exit(code)
}
dispatchMain()
