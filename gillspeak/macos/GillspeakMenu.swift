import Cocoa
import Darwin

/// Menu bar app: a pill while gillspeak is listening, and commands for the daemon.
let socketPath = ProcessInfo.processInfo.environment["GILLSPEAK_SOCKET"]
    ?? (NSHomeDirectory() as NSString).appendingPathComponent("Library/Application Support/gillspeak/gillspeak.sock")
let runtimeDir = (socketPath as NSString).deletingLastPathComponent
let statePath = (runtimeDir as NSString).appendingPathComponent("gillspeak-state")
let levelsPath = (runtimeDir as NSString).appendingPathComponent("gillspeak-levels.sock")
let pythonBin = ProcessInfo.processInfo.environment["GILLSPEAK_PYTHON"] ?? "/usr/bin/python3"

let lime = NSColor(calibratedRed: 0.78, green: 0.94, blue: 0.30, alpha: 1)
let night = NSColor(calibratedRed: 0.07, green: 0.08, blue: 0.06, alpha: 0.94)
let dotRed = NSColor(calibratedRed: 0.90, green: 0.25, blue: 0.22, alpha: 1)

final class Levels: NSObject {
    private let lock = NSLock()
    private var peaks: [CGFloat] = [0.15, 0.15, 0.15]
    private var running = true

    func start() {
        Thread.detachNewThread { [weak self] in
            self?.readLoop()
        }
    }

    func stop() {
        lock.lock()
        running = false
        lock.unlock()
    }

    func bars() -> [CGFloat] {
        lock.lock()
        defer { lock.unlock() }
        return peaks
    }

    private func stillRunning() -> Bool {
        lock.lock()
        defer { lock.unlock() }
        return running
    }

    private func push(_ peak: CGFloat) {
        lock.lock()
        peaks = [peaks[1], peaks[2], min(1, max(0.12, peak))]
        lock.unlock()
    }

    private func readLoop() {
        while stillRunning() {
            let fd = connectUnix(levelsPath)
            if fd < 0 {
                Thread.sleep(forTimeInterval: 0.4)
                continue
            }
            var buf = Data()
            var tmp = [UInt8](repeating: 0, count: 4096)
            while stillRunning() {
                let n = Darwin.read(fd, &tmp, tmp.count)
                if n <= 0 { break }
                buf.append(contentsOf: tmp.prefix(n))
                while buf.count >= 16 {
                    let frame = buf.prefix(16)
                    buf.removeFirst(16)
                    let low = frame.subdata(in: 4..<8).withUnsafeBytes { $0.load(as: Float.self) }
                    let high = frame.subdata(in: 8..<12).withUnsafeBytes { $0.load(as: Float.self) }
                    push(CGFloat(max(abs(low), abs(high))))
                }
            }
            close(fd)
        }
    }
}

final class PillView: NSView {
    var recording = false
    var bars: [CGFloat] = [0.15, 0.15, 0.15]
    var phase = 0

    override func draw(_ dirtyRect: NSRect) {
        let rect = bounds.insetBy(dx: 1, dy: 1)
        let path = NSBezierPath(roundedRect: rect, xRadius: rect.height / 2, yRadius: rect.height / 2)
        night.setFill()
        path.fill()
        if recording {
            dotRed.setFill()
            NSBezierPath(ovalIn: NSRect(x: 14, y: (bounds.height - 8) / 2, width: 8, height: 8)).fill()
            for (i, level) in bars.enumerated() {
                let h = max(6, (bounds.height - 16) * level)
                let bar = NSRect(x: 32 + CGFloat(i) * 14, y: (bounds.height - h) / 2, width: 6, height: h)
                lime.setFill()
                NSBezierPath(roundedRect: bar, xRadius: 3, yRadius: 3).fill()
            }
        } else {
            for i in 0..<3 {
                let on = i == phase % 3
                (on ? lime : lime.withAlphaComponent(0.35)).setFill()
                let dot = NSRect(x: 28 + CGFloat(i) * 16, y: (bounds.height - 8) / 2, width: 8, height: 8)
                NSBezierPath(ovalIn: dot).fill()
            }
        }
    }
}

final class App: NSObject, NSApplicationDelegate {
    let status = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
    let panel = NSPanel(
        contentRect: NSRect(x: 0, y: 0, width: 88, height: 40),
        styleMask: [.borderless, .nonactivatingPanel],
        backing: .buffered,
        defer: false
    )
    let pill = PillView(frame: NSRect(x: 0, y: 0, width: 88, height: 40))
    let levels = Levels()
    var timer: Timer?
    var shown = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.accessory)
        status.button?.title = "g"
        status.button?.font = NSFont.systemFont(ofSize: 14, weight: .bold)
        let menu = NSMenu()
        menu.addItem(item("Dictate", action: #selector(dictate)))
        menu.addItem(item("Cancel", action: #selector(cancel)))
        menu.addItem(item("Paste last", action: #selector(pasteLast)))
        menu.addItem(.separator())
        menu.addItem(item("Download speech model…", action: #selector(downloadModels)))
        menu.addItem(item("Allow keyboard and paste…", action: #selector(openAccessibility)))
        menu.addItem(.separator())
        menu.addItem(item("Quit gillspeak", action: #selector(quit)))
        status.menu = menu

        panel.isFloatingPanel = true
        panel.level = .floating
        panel.backgroundColor = .clear
        panel.isOpaque = false
        panel.hasShadow = true
        panel.hidesOnDeactivate = false
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        panel.ignoresMouseEvents = true
        pill.wantsLayer = false
        panel.contentView = pill

        levels.start()
        timer = Timer.scheduledTimer(withTimeInterval: 1.0 / 30.0, repeats: true) { [weak self] _ in
            self?.tick()
        }
    }

    func item(_ title: String, action: Selector) -> NSMenuItem {
        let row = NSMenuItem(title: title, action: action, keyEquivalent: "")
        row.target = self
        return row
    }

    func tick() {
        let state = (try? String(contentsOfFile: statePath, encoding: .utf8))?.trimmingCharacters(in: .whitespacesAndNewlines) ?? "idle"
        let active = state == "recording" || state == "processing"
        pill.recording = state == "recording"
        pill.bars = levels.bars()
        if state == "processing" {
            pill.phase += 1
        }
        if active && !shown {
            place()
            panel.orderFrontRegardless()
            shown = true
        } else if !active && shown {
            panel.orderOut(nil)
            shown = false
        } else if active {
            pill.needsDisplay = true
        }
    }

    func place() {
        let screen = NSScreen.main?.visibleFrame ?? NSRect(x: 0, y: 0, width: 800, height: 600)
        let size = panel.frame.size
        let x = screen.midX - size.width / 2
        let y = screen.minY + 72
        panel.setFrameOrigin(NSPoint(x: x, y: y))
    }

    @objc func dictate() { _ = request(["cmd": "toggle"]) }
    @objc func cancel() { _ = request(["cmd": "cancel"]) }
    @objc func pasteLast() { _ = request(["cmd": "paste_last"]) }

    @objc func downloadModels() {
        let task = Process()
        task.executableURL = URL(fileURLWithPath: pythonBin)
        task.arguments = ["-m", "gillspeak", "download-models"]
        task.standardOutput = FileHandle.nullDevice
        task.standardError = FileHandle.nullDevice
        try? task.run()
    }

    @objc func openAccessibility() {
        NSWorkspace.shared.open(URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility")!)
    }

    @objc func quit() {
        levels.stop()
        NSApp.terminate(nil)
    }
}

func request(_ body: [String: Any]) -> [String: Any]? {
    let fd = connectUnix(socketPath)
    if fd < 0 { return nil }
    defer { close(fd) }
    guard var payload = try? JSONSerialization.data(withJSONObject: body) else { return nil }
    payload.append(0x0A)
    let wrote = payload.withUnsafeBytes { raw -> Int in
        guard let base = raw.baseAddress else { return -1 }
        return Darwin.write(fd, base, raw.count)
    }
    if wrote <= 0 { return nil }
    var buf = [UInt8]()
    var byte: UInt8 = 0
    while Darwin.read(fd, &byte, 1) == 1 {
        if byte == 0x0A { break }
        buf.append(byte)
        if buf.count > 1_000_000 { break }
    }
    return try? JSONSerialization.jsonObject(with: Data(buf)) as? [String: Any]
}

func connectUnix(_ path: String) -> Int32 {
    let fd = socket(AF_UNIX, SOCK_STREAM, 0)
    if fd < 0 { return -1 }
    var addr = sockaddr_un()
    addr.sun_family = sa_family_t(AF_UNIX)
    let bytes = Array(path.utf8CString)
    let copied = withUnsafeMutableBytes(of: &addr.sun_path) { raw -> Bool in
        guard bytes.count <= raw.count, let dst = raw.baseAddress else { return false }
        bytes.withUnsafeBytes { src in
            if let base = src.baseAddress { dst.copyMemory(from: base, byteCount: bytes.count) }
        }
        return true
    }
    if !copied {
        close(fd)
        return -1
    }
    let size = socklen_t(MemoryLayout<sockaddr_un>.size)
    let result = withUnsafePointer(to: &addr) {
        $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { Darwin.connect(fd, $0, size) }
    }
    if result != 0 {
        close(fd)
        return -1
    }
    return fd
}

var lockFD: Int32 = -1

func singleInstance() -> Bool {
    let path = (runtimeDir as NSString).appendingPathComponent("menu.lock")
    try? FileManager.default.createDirectory(atPath: runtimeDir, withIntermediateDirectories: true)
    let fd = open(path, O_CREAT | O_RDWR, 0o600)
    if fd < 0 { return true }
    if flock(fd, LOCK_EX | LOCK_NB) != 0 {
        close(fd)
        return false
    }
    lockFD = fd
    return true
}

let app = NSApplication.shared
let delegate = App()
if singleInstance() {
    app.delegate = delegate
    app.run()
}
