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
    /// Three seconds of 10 ms frames. A skipped sequence number starts a new recording.
    private let capacity = 300
    private let lock = NSLock()
    private var history: [Float] = []
    private var latest: Float = -120
    private var lastSeq: UInt32?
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

    func snapshot() -> (history: [Float], latest: Float) {
        lock.lock()
        defer { lock.unlock() }
        return (history, latest)
    }

    private func stillRunning() -> Bool {
        lock.lock()
        defer { lock.unlock() }
        return running
    }

    private func push(seq: UInt32, dbfs: Float) {
        lock.lock()
        if let lastSeq, seq != lastSeq &+ 1 {
            history.removeAll(keepingCapacity: true)
        }
        lastSeq = seq
        history.append(dbfs)
        if history.count > capacity {
            history.removeFirst(history.count - capacity)
        }
        latest = dbfs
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
                    let seq = frame.subdata(in: 0..<4).withUnsafeBytes { $0.load(as: UInt32.self) }
                    let dbfs = frame.subdata(in: 12..<16).withUnsafeBytes { $0.load(as: Float.self) }
                    push(seq: seq, dbfs: dbfs)
                }
            }
            close(fd)
        }
    }
}

final class PillView: NSView {
    /// -48 dBFS is the center line (silence). 0 dBFS reaches the top and bottom edge.
    private let centerDbfs: Float = -48
    private let meterFloor: Float = -60
    var recording = false
    var history: [Float] = []
    var latest: Float = -120
    var meter: Float = -120
    var held: Float = -120
    var phase: CGFloat = 0

    override func draw(_ dirtyRect: NSRect) {
        let rect = bounds.insetBy(dx: 1, dy: 1)
        let card = NSBezierPath(roundedRect: rect, xRadius: rect.height / 2, yRadius: rect.height / 2)
        night.setFill()
        card.fill()

        let wave = NSRect(x: 28, y: 10, width: bounds.width - 40, height: bounds.height - 18)
        if recording {
            dotRed.setFill()
            NSBezierPath(ovalIn: NSRect(x: 14, y: (bounds.height - 8) / 2, width: 8, height: 8)).fill()
            drawWave(in: wave, samples: history)
            drawMeter(in: NSRect(x: wave.minX, y: 6, width: wave.width, height: 3))
        } else {
            drawTravelingWave(in: wave)
        }
    }

    /// Loudness as a fraction of the distance from the center line to the edge.
    private func reach(_ dbfs: Float) -> CGFloat {
        CGFloat(min(1, max(0, (dbfs - centerDbfs) / -centerDbfs)))
    }

    private func drawWave(in wave: NSRect, samples: [Float]) {
        let columns = max(1, Int(wave.width))
        let midY = wave.midY
        let half = wave.height / 2
        let shown = samples.suffix(columns)
        let startX = wave.maxX - CGFloat(shown.count)
        NSColor.white.withAlphaComponent(0.18).setStroke()
        let center = NSBezierPath()
        center.move(to: NSPoint(x: wave.minX, y: midY))
        center.line(to: NSPoint(x: wave.maxX, y: midY))
        center.lineWidth = 1
        center.stroke()
        lime.setFill()
        for (i, sample) in shown.enumerated() {
            let h = max(1, half * reach(sample))
            let column = NSRect(x: startX + CGFloat(i), y: midY - h, width: 1, height: h * 2)
            NSBezierPath(rect: column).fill()
        }
    }

    private func drawMeter(in bar: NSRect) {
        NSColor.white.withAlphaComponent(0.12).setFill()
        NSBezierPath(roundedRect: bar, xRadius: 1.5, yRadius: 1.5).fill()
        let span = 0 - meterFloor
        let fill = CGFloat(min(1, max(0, (meter - meterFloor) / span)))
        let color: NSColor = meter >= -3 ? dotRed : (meter >= -12 ? NSColor(calibratedRed: 0.95, green: 0.72, blue: 0.20, alpha: 1) : lime)
        color.setFill()
        NSBezierPath(rect: NSRect(x: bar.minX, y: bar.minY, width: max(2, bar.width * fill), height: bar.height)).fill()
        let tick = CGFloat(min(1, max(0, (held - meterFloor) / span)))
        NSColor.white.setFill()
        NSBezierPath(rect: NSRect(x: bar.minX + bar.width * tick, y: bar.minY - 1, width: 2, height: bar.height + 2)).fill()
    }

    private func drawTravelingWave(in wave: NSRect) {
        let path = NSBezierPath()
        let midY = wave.midY
        let amp = wave.height * 0.28
        path.move(to: NSPoint(x: wave.minX, y: midY))
        var x = wave.minX
        while x <= wave.maxX {
            let y = midY + sin((x - wave.minX) * 0.08 + phase) * amp
            path.line(to: NSPoint(x: x, y: y))
            x += 2
        }
        lime.setStroke()
        path.lineWidth = 2
        path.lineCapStyle = .round
        path.stroke()
    }
}

final class App: NSObject, NSApplicationDelegate {
    let status = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
    let panel = NSPanel(
        contentRect: NSRect(x: 0, y: 0, width: 280, height: 56),
        styleMask: [.borderless, .nonactivatingPanel],
        backing: .buffered,
        defer: false
    )
    let pill = PillView(frame: NSRect(x: 0, y: 0, width: 280, height: 56))
    var lastTick = CACurrentMediaTime()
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
        let now = CACurrentMediaTime()
        let dt = min(0.1, now - lastTick)
        lastTick = now
        let snap = levels.snapshot()
        pill.recording = state == "recording"
        pill.history = snap.history
        pill.latest = snap.latest
        if state == "recording" {
            if snap.latest > pill.meter { pill.meter = snap.latest }
            else { pill.meter += (snap.latest - pill.meter) * Float(min(1, dt / 0.3)) }
            if snap.latest >= pill.held { pill.held = snap.latest }
            else { pill.held = max(snap.latest, pill.held - 12 * Float(dt)) }
        } else {
            pill.phase += CGFloat(dt) * 6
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
