import SwiftUI
import UIKit
import AVFoundation

/// The scanner receives only QR metadata. No photo, video, audio or
/// clipboard contents are read or saved by the app.
private struct CameraPreview: UIViewControllerRepresentable {
    let result: (String?) -> Void

    func makeUIViewController(context: Context) -> ScannerController {
        ScannerController(result: result)
    }
    func updateUIViewController(_ controller: ScannerController, context: Context) {}
    static func dismantleUIViewController(_ controller: ScannerController, coordinator: ()) {
        controller.stop()
    }

    final class ScannerController: UIViewController, AVCaptureMetadataOutputObjectsDelegate {
        private let session = AVCaptureSession()
        private let queue = DispatchQueue(label: "org.kidontrack.qr")
        private var preview: AVCaptureVideoPreviewLayer?
        private var result: ((String?) -> Void)?

        init(result: @escaping (String?) -> Void) {
            self.result = result
            super.init(nibName: nil, bundle: nil)
        }
        required init?(coder: NSCoder) { return nil }

        override func viewDidLoad() {
            super.viewDidLoad()
            view.backgroundColor = .black
            Task { @MainActor [weak self] in
                let allowed = await AVCaptureDevice.requestAccess(for: .video)
                guard let self, self.result != nil else { return }
                guard allowed, let device = AVCaptureDevice.default(for: .video),
                      let input = try? AVCaptureDeviceInput(device: device),
                      self.session.canAddInput(input) else { self.finish(nil); return }
                self.session.addInput(input)
                let output = AVCaptureMetadataOutput()
                guard self.session.canAddOutput(output) else { self.finish(nil); return }
                self.session.addOutput(output)
                guard output.availableMetadataObjectTypes.contains(.qr) else { self.finish(nil); return }
                output.setMetadataObjectsDelegate(self, queue: .main)
                output.metadataObjectTypes = [.qr]
                let layer = AVCaptureVideoPreviewLayer(session: self.session)
                layer.videoGravity = .resizeAspectFill
                self.preview = layer
                self.view.layer.addSublayer(layer)
                self.view.setNeedsLayout()
                let capture = self.session
                self.queue.async { capture.startRunning() }
            }
        }

        override func viewDidLayoutSubviews() {
            super.viewDidLayoutSubviews()
            preview?.frame = view.bounds
            if let orientation = view.window?.windowScene?.interfaceOrientation,
               let direction = AVCaptureVideoOrientation(rawValue: orientation.rawValue),
               let connection = preview?.connection, connection.isVideoOrientationSupported {
                connection.videoOrientation = direction
            }
        }

        func metadataOutput(_ output: AVCaptureMetadataOutput, didOutput objects: [AVMetadataObject],
                            from connection: AVCaptureConnection) {
            guard objects.count == 1, let qr = objects.first as? AVMetadataMachineReadableCodeObject,
                  let raw = qr.stringValue else { return }
            finish(raw)
        }

        private func finish(_ raw: String?) {
            let handler = result
            stop()
            handler?(raw)
        }

        func stop() {
            result = nil
            let capture = session
            queue.async { if capture.isRunning { capture.stopRunning() } }
        }
    }
}

struct FamilyScanner: View {
    enum Mode: String, Identifiable {
        case camera, manual
        var id: String { rawValue }
    }
    let mode: Mode
    let connect: (URL, FamilyTLS?) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var raw = ""
    @State private var selected: URL?
    @State private var pin: FamilyTLS?
    @State private var invalid = false
    @State private var unavailable = false

    private func review(_ code: String) {
        guard selected == nil else { return }
        raw = ""
        invalid = false
        do {
            if code.hasPrefix("KOT1|") {
                let qr = try FamilyQR(code)
                pin = try FamilyTLS(qr)
                selected = qr.invitation
            } else {
                guard code.utf8.count <= 512, let url = PrivateOrigin.invitation(code),
                      url.fragment != nil else { throw FamilyQR.Failure.invalid }
                selected = url
            }
        } catch { invalid = true }
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    if let selected, let origin = PrivateOrigin.from(selected) {
                        Label("KidOnTrack", systemImage: "lock.shield").font(.title2.bold())
                        Text(origin).font(.headline.monospaced()).textSelection(.enabled)
                        if let pin {
                            VStack(alignment: .leading, spacing: 8) {
                                Text(verbatim: "SHA-256").font(.caption.bold()).foregroundStyle(.secondary)
                                Text(pin.fingerprint.uppercased()).font(.callout.monospaced()).textSelection(.enabled)
                            }.padding().background(.quaternary, in: RoundedRectangle(cornerRadius: 16))
                        }
                        Text("Only connect if you trust the source of this QR code.")
                        Button {
                            let approved = self.pin
                            dismiss()
                            connect(selected, approved)
                        } label: {
                            Label("Connect", systemImage: "lock.fill").frame(maxWidth: .infinity, minHeight: 44)
                        }.buttonStyle(.borderedProminent).accessibilityIdentifier("kot-qr-approve")
                    } else {
                        if mode == .camera && !invalid && !unavailable {
                            CameraPreview { code in
                                guard let code else { unavailable = true; return }
                                review(code)
                            }
                            .aspectRatio(1, contentMode: .fit)
                            .clipShape(RoundedRectangle(cornerRadius: 24))
                            .overlay(RoundedRectangle(cornerRadius: 24).stroke(.mint, lineWidth: 3))
                        }
                        if invalid || unavailable {
                            Text(invalid ? LocalizedStringKey("Invalid QR code") :
                                LocalizedStringKey("Camera unavailable. Enter the QR text."))
                                .foregroundStyle(.red)
                        }
                        SecureField("QR text", text: $raw)
                            .accessibilityIdentifier("kot-qr-text")
                            .textInputAutocapitalization(.never).autocorrectionDisabled()
                            .textFieldStyle(.roundedBorder).privacySensitive()
                            .onSubmit { review(raw) }
                        Button { review(raw) } label: {
                            Label("Check QR code", systemImage: "qrcode").frame(maxWidth: .infinity, minHeight: 44)
                        }.buttonStyle(.borderedProminent).disabled(raw.isEmpty)
                    }
                }.frame(maxWidth: 460).padding(24)
            }
            .navigationTitle("KidOnTrack")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(role: .cancel) { dismiss() } label: {
                        Image(systemName: "xmark.circle.fill").imageScale(.large).frame(width: 44, height: 44)
                    }.accessibilityLabel("Cancel")
                }
            }
        }
    }
}
