"use client";

import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import { hasCameraApi, photoName } from "@/lib/scan";
import { Row, Select } from "@/components/ui";

type View = "wait" | "live" | "denied" | "missing";

const PROBLEMS: Record<"denied" | "missing", string> = {
  denied: "카메라 권한이 없습니다. 브라우저의 사이트 설정에서 카메라를 허용하거나 사진 파일을 고르세요.",
  missing: "카메라를 찾지 못했습니다. 사진 파일을 고르세요.",
};

type PhotoCapture = new (track: MediaStreamTrack) => { takePhoto(): Promise<Blob> };

const jpegFromVideo = (video: HTMLVideoElement) =>
  new Promise<Blob | null>((resolve) => {
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d")?.drawImage(video, 0, 0);
    canvas.toBlob(resolve, "image/jpeg", 0.95);
  });

/** 사진 찍기 창. open이 참이면 showModal()로 열고 카메라를 켠다. 닫히거나 사라지면 카메라를 끈다. */
export default function CameraDialog({
  open,
  onClose,
  onCapture,
}: {
  open: boolean;
  onClose: () => void;
  onCapture: (file: File) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const [view, setView] = useState<View>("wait");
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [deviceId, setDeviceId] = useState(""); // 사용자가 고른 카메라. 비면 후면 카메라를 바란다
  const [current, setCurrent] = useState(""); // 지금 켜진 카메라
  const [shots, setShots] = useState(0);
  const [note, setNote] = useState("");

  // 창 여닫기. 이미 열린 창에 showModal()을 다시 부르면 예외라 상태를 보고 부른다.
  useEffect(() => {
    const d = dialog.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    else if (!open && d.open) d.close();
  }, [open]);

  // 카메라 켜기. 정리 함수가 스트림을 끈다. 스트림이 오기 전에 정리 함수가 불렸으면 늦게 온 스트림도 바로 끈다.
  useEffect(() => {
    if (!open) return;
    const el = video.current; // <video>는 늘 그려져 있어 이 값이 바뀌지 않는다
    let cancelled = false;
    let stream: MediaStream | undefined;
    const stop = (s?: MediaStream) => s?.getTracks().forEach((t) => t.stop());

    (async () => {
      if (!hasCameraApi(navigator)) {
        setView("missing");
        return;
      }
      try {
        const size = { width: { ideal: 4096 }, height: { ideal: 2160 } };
        const s = await navigator.mediaDevices.getUserMedia({
          video: deviceId ? { deviceId: { exact: deviceId }, ...size } : { facingMode: { ideal: "environment" }, ...size },
        });
        if (cancelled) {
          stop(s);
          return;
        }
        stream = s;
        if (el) el.srcObject = s;
        setCurrent(s.getVideoTracks()[0]?.getSettings().deviceId ?? "");
        setView("live");
        // 권한을 받은 뒤라야 목록에 이름이 붙는다
        const all = await navigator.mediaDevices.enumerateDevices();
        if (!cancelled) setDevices(all.filter((x) => x.kind === "videoinput"));
      } catch (err) {
        if (!cancelled) setView(err instanceof DOMException && err.name === "NotAllowedError" ? "denied" : "missing");
      }
    })();

    return () => {
      cancelled = true;
      stop(stream);
      if (el) el.srcObject = null;
    };
  }, [open, deviceId]);

  const shooting = useRef(false); // 찍는 중의 연타를 막는다. 같은 렌더 안의 두 번째 클릭도 막도록 상태가 아닌 ref로 둔다

  const shoot = async () => {
    const v = video.current;
    const track = (v?.srcObject as MediaStream | null)?.getVideoTracks()[0];
    if (!v || !track || shooting.current) return;
    shooting.current = true;
    try {
      setNote("");
      let blob: Blob | null = null;
      const Capture = (window as unknown as { ImageCapture?: PhotoCapture }).ImageCapture;
      if (Capture) {
        try {
          // 끝나지 않는 카메라가 있어 3초가 지나면 화면 캡처로 간다
          const shot = await Promise.race([
            new Capture(track).takePhoto(),
            new Promise<null>((resolve) => setTimeout(() => resolve(null), 3000)),
          ]);
          if (shot?.type === "image/jpeg") blob = shot;
        } catch {
          // 지원하지 않는 카메라는 아래의 화면 캡처로 간다
        }
      }
      blob ??= await jpegFromVideo(v);
      if (!blob) {
        setNote("사진을 만들지 못했습니다.");
        return;
      }
      onCapture(new File([blob], photoName(new Date()), { type: "image/jpeg" }));
      setShots((n) => n + 1);
    } finally {
      shooting.current = false;
    }
  };

  const live = view === "live";

  return (
    <dialog
      ref={dialog}
      className="modal"
      aria-labelledby="cam-h"
      // 가림막(dialog 자신)을 누르면 닫는다
      onClick={(e) => {
        if (e.target === e.currentTarget) e.currentTarget.close();
      }}
      // Esc, 바깥 누르기, 닫기 버튼은 여기로 온다. 부모가 open을 거짓으로 바꿔 닫은 경우에는 되부르지 않는다.
      onClose={() => {
        setShots(0);
        setNote("");
        setView("wait");
        setDevices([]);
        setDeviceId("");
        if (open) onClose();
      }}
    >
      <div className="win-h">
        <h2 id="cam-h">사진 찍기</h2>
        <form method="dialog">
          <button className="icon-btn" type="submit" aria-label="닫기" title="닫기">
            <X className="ic" aria-hidden="true" />
          </button>
        </form>
      </div>

      <div className="pad stack">
        <div className="cam-view">
          <video ref={video} autoPlay playsInline muted aria-label="카메라 화면" style={live ? undefined : { display: "none" }} />
          {(view === "denied" || view === "missing") && (
            <div className="empty">
              <p>{PROBLEMS[view]}</p>
            </div>
          )}
        </div>
        <p className="hint">종이 전체가 보이게, 위에서 수직으로, 1배 렌즈로</p>
      </div>

      {live && devices.length > 1 && (
        <dl className="rows">
          <Row label={<label htmlFor="cam-dev">카메라</label>}>
            <Select
              id="cam-dev"
              value={deviceId || current}
              onChange={setDeviceId}
              options={devices.map((d, i) => [d.deviceId, d.label || `카메라 ${i + 1}`] as const)}
            />
          </Row>
        </dl>
      )}

      <div className="pad">
        <div className="btn-row">
          {live && (
            <button className="btn" type="button" onClick={shoot}>
              찍기
            </button>
          )}
          <button className="btn" type="button" onClick={() => picker.current?.click()}>
            사진 파일 고르기
          </button>
          <span className="hint" role="status">
            {note || (shots > 0 && `${shots}장 찍었습니다`)}
          </span>
        </div>
        <input
          ref={picker}
          type="file"
          accept="image/jpeg,image/png"
          multiple
          hidden
          onChange={(e) => {
            Array.from(e.target.files ?? []).forEach(onCapture);
            e.target.value = "";
          }}
        />
      </div>
    </dialog>
  );
}
