export function HandoffScreen(props: {
  variant: "login" | "data"
  fieldDescription?: string
  onDone: () => void
}) {
  const { variant, fieldDescription, onDone } = props

  if (variant === "login") {
    return (
      <div className="absolute inset-0 z-50 flex flex-col items-center justify-center gap-4 bg-white px-6 text-center">
        <div className="text-3xl">\uD83D\uDD12</div>
        <div className="text-lg font-semibold">Đăng nhập vào Cổng Dịch vụ công Quốc Gia</div>
        <div className="text-sm text-slate-700">
          Vui lòng đăng nhập bằng tài khoản của bạn trên trang web.
          <br />
          Tôi sẽ tiếp tục hướng dẫn ngay khi bạn đã đăng nhập xong.
        </div>
        <button
          className="w-full max-w-xs rounded-md bg-emerald-600 px-4 py-2 text-sm font-semibold text-white"
          onClick={onDone}
        >
          Tôi đã đăng nhập ✓
        </button>
        <div className="text-xs text-slate-500">Tôi không thu thập hoặc lưu trữ thông tin đăng nhập của bạn.</div>
      </div>
    )
  }

  return (
    <div className="absolute inset-0 z-40 flex flex-col justify-end bg-white/80">
      <div className="rounded-t-xl border-t border-slate-200 bg-white p-4">
        <div className="text-sm font-semibold">Bước bảo mật</div>
        <div className="mt-2 text-sm text-slate-700">Vui lòng điền: {fieldDescription}</div>
        <div className="mt-1 text-xs text-slate-500">Tôi sẽ không xem hoặc lưu thông tin này.</div>
        <button
          className="mt-4 w-full rounded-md bg-emerald-600 px-4 py-2 text-sm font-semibold text-white"
          onClick={onDone}
        >
          Xong rồi ✓
        </button>
      </div>
    </div>
  )
}
