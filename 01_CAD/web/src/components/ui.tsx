"use client";

import { useRef, useState, type CSSProperties, type FormEvent, type ReactNode } from "react";
import { ArrowRight, Camera, File as FileIcon, Search } from "lucide-react";
import { Art, categoryArt, type ArtName } from "@/components/art";

/* 여러 화면이 함께 쓰는 작은 부품. 모양은 globals.css의 클래스가 정한다(디자인_양식.md 7절). */

/** 속성 행. <dl className="rows"> 안에 둔다. */
export function Row({ label, mono, children }: { label: ReactNode; mono?: boolean; children: ReactNode }) {
  return (
    <div className="row">
      <dt>{label}</dt>
      <dd className={mono ? "mono" : undefined}>{children}</dd>
    </div>
  );
}

/** 태그 칩. kind를 주면 앞에 상태색 점이 붙는 상태 칩이 된다. dot은 상태색 없이 점만 붙인다(꺼짐). */
export function Tag({
  kind,
  dot,
  children,
}: {
  kind?: "ok" | "warn" | "err" | "best";
  dot?: boolean;
  children: ReactNode;
}) {
  const withDot = dot || (kind && kind !== "best");
  return (
    <span className={`tag${kind ? ` ${kind}` : ""}`}>
      {withDot && <i />}
      {children}
    </span>
  );
}

/** 작은 탭과 켬/끔 알약 쌍. 하나만 눌려 있는 버튼 묶음이다(aria-pressed). */
export function Seg<T extends string>({
  label,
  options,
  value,
  onChange,
  variant = "seg",
  className = "",
  disabled,
}: {
  label: string;
  options: readonly (readonly [T, string])[];
  value: T;
  onChange: (value: T) => void;
  variant?: "seg" | "pair";
  className?: string;
  /** 이 열쇠의 단추는 disabled다 */
  disabled?: readonly T[];
}) {
  return (
    <div className={`${variant} ${className}`.trim()} role="group" aria-label={label}>
      {options.map(([key, text]) => (
        <button key={key} type="button" aria-pressed={key === value} disabled={disabled?.includes(key)} onClick={() => onChange(key)}>
          {text}
        </button>
      ))}
    </div>
  );
}

/** 알약 선택 상자. */
export function Select({
  label,
  value,
  onChange,
  options,
  block,
  id,
  disabled,
}: {
  label?: string;
  value: string;
  onChange: (value: string) => void;
  options: readonly (readonly [string, string])[];
  block?: boolean;
  id?: string;
  disabled?: boolean;
}) {
  return (
    <span className={`select${block ? " block" : ""}`}>
      <select id={id} aria-label={label} value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
        {options.map(([key, text]) => (
          <option key={key} value={key}>
            {text}
          </option>
        ))}
      </select>
    </span>
  );
}

/** 진행 막대. 색만으로 상태를 알리지 않도록 수치나 상태 글자를 함께 적는다. */
export function Progress({
  label,
  value,
  max = 1,
  text,
  of,
  running,
  dot,
}: {
  label: ReactNode;
  /** 값이 없으면 null. 막대를 비우고 "없음"으로 적는다. */
  value: number | null;
  max?: number;
  text?: string;
  of?: string;
  running?: boolean;
  /** 채널 색 점(8px). 막대에는 칠하지 않는다. */
  dot?: string;
}) {
  const ratio = value == null ? 0 : Math.max(0, Math.min(1, value / max));
  return (
    <div className={value == null ? "none" : undefined}>
      <div className="bar-h">
        <span>
          {dot && <i className="dot" style={{ "--c": dot } as CSSProperties} />}
          {label}
        </span>
        <span>
          <b>{value == null ? "없음" : (text ?? value.toFixed(2))}</b>
          {of && <span className="of"> / {of}</span>}
        </span>
      </div>
      <div
        className={`bar${running ? " run" : ""}`}
        role="progressbar"
        aria-label={typeof label === "string" ? label : undefined}
        aria-valuemin={0}
        aria-valuemax={max}
        aria-valuenow={value ?? 0}
      >
        <i style={{ width: `${ratio * 100}%` }} />
      </div>
    </div>
  );
}

/** 검색칸. 실행은 칸 안의 주황 원형 버튼이다. */
export function SearchField({
  label,
  placeholder,
  value,
  onChange,
  onSubmit,
  disabled,
}: {
  label: string;
  placeholder?: string;
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  disabled?: boolean;
}) {
  const submit = (e: FormEvent) => {
    e.preventDefault();
    onSubmit();
  };
  return (
    <form className="search" role="search" onSubmit={submit}>
      <Search className="ic" aria-hidden="true" />
      <input
        type="text"
        aria-label={label}
        placeholder={placeholder ?? label}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
      <button className="icon-btn fill search-go" type="submit" aria-label="검색" title="검색" disabled={disabled}>
        <ArrowRight className="ic" aria-hidden="true" />
      </button>
    </form>
  );
}

/** 썸네일 칸. 그림이 없거나 읽지 못하면 분류 도형을, 짝이 없는 분류면 파일 아이콘을 둔다. */
export function Thumb({ src, category, small }: { src?: string; category?: string; small?: boolean }) {
  const [failed, setFailed] = useState<string | null>(null);
  const art = categoryArt(category);
  return (
    <span className={`thumb${small ? " sm" : ""}`}>
      {src && failed !== src ? (
        // eslint-disable-next-line @next/next/no-img-element -- 백엔드가 내주는 그림이라 next/image의 최적화 대상이 아니다
        <img src={src} alt="" loading="lazy" onError={() => setFailed(src)} />
      ) : art ? (
        <Art name={art} className="pic" />
      ) : (
        <FileIcon className="ic" aria-hidden="true" />
      )}
    </span>
  );
}

/** 빈 상태. 뜻은 그림이 아니라 아래 한 줄이 전한다. */
export function Empty({
  art,
  icon,
  title,
  small,
  box,
  children,
}: {
  art?: ArtName;
  icon?: ReactNode;
  title: ReactNode;
  small?: ReactNode;
  box?: boolean;
  children?: ReactNode;
}) {
  return (
    <div className={`empty${box ? " box" : ""}`}>
      {art ? <Art name={art} className="art" /> : icon}
      <p>{title}</p>
      {small && <small>{small}</small>}
      {children}
    </div>
  );
}

/** 폰에서 카메라로 사진 한 장을 찍어 넘기는 버튼. 폰 배치에서만 보인다(.only-phone). 찍지 않고 닫으면 아무 일도 없다. */
export function CameraButton({ onPhoto, disabled }: { onPhoto: (f: File) => void; disabled?: boolean }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <button className="btn only-phone" type="button" disabled={disabled} onClick={() => input.current?.click()}>
        <Camera className="ic" aria-hidden />
        사진 찍기
      </button>
      <input
        ref={input}
        type="file"
        accept="image/jpeg,image/png"
        capture="environment"
        hidden
        onChange={(e) => {
          const f = e.target.files?.[0];
          e.target.value = "";
          if (f) onPhoto(f);
        }}
      />
    </>
  );
}

/** 실패 알림 줄. 사유는 서버가 준 글을 그대로 붙인다. */
export function Alert({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="alert" role="alert">
      <i className="dot" style={{ "--c": "var(--err)" } as CSSProperties} />
      <span>{children}</span>
      {action}
    </div>
  );
}
