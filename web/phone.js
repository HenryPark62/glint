// 휴대폰 보기(/phone). PC 창 크기에 맞춰 휴대폰 틀의 배율을 정하고, 틀 안의 서비스 화면을 새로 고친다.
// 서비스 화면 자체가 이미 휴대폰에 맞춰져 있으므로, 진짜 휴대폰에서 열면 틀 없이 서비스로 보낸다.
"use strict";

{
  const PHONE_W = 424; // phone.css 의 .phone 크기
  const PHONE_H = 872;

  const onPhone = matchMedia("(max-width: 640px)").matches
    || (matchMedia("(pointer: coarse)").matches && Math.min(screen.width, screen.height) <= 640);

  if (onPhone) {
    location.replace("/");
  } else {
    document.addEventListener("DOMContentLoaded", () => {
      const root = document.documentElement;
      const stage = document.querySelector(".stage");
      const info = document.querySelector(".info");
      const frame = document.getElementById("screen");
      const reload = document.getElementById("reload");

      // 창 안에 틀 전체가 스크롤 없이 들어가는 가장 큰 배율. 실제 크기보다 키우지는 않는다
      const fit = () => {
        const cs = getComputedStyle(stage);
        const px = (name) => parseFloat(cs[name]) || 0;
        const wide = cs.getPropertyValue("--wide").trim() === "1";
        const width = root.clientWidth - px("paddingLeft") - px("paddingRight");
        let height = innerHeight - px("paddingTop") - px("paddingBottom");
        if (!wide) height -= info.offsetHeight + px("rowGap");
        const s = Math.min(1, height / PHONE_H, wide ? 1 : width / PHONE_W);
        root.style.setProperty("--s", String(Math.max(0.3, Math.floor(s * 1000) / 1000)));
      };

      let queued = 0;
      const refit = () => { cancelAnimationFrame(queued); queued = requestAnimationFrame(fit); };
      fit();
      addEventListener("resize", refit);
      new ResizeObserver(refit).observe(info); // 글꼴이 늦게 와서 안내 줄 높이가 바뀔 때
      document.fonts?.ready.then(refit);

      // 주소 뒤의 #agent 같은 위치는 지우고 처음 화면부터 다시 연다
      reload.addEventListener("click", () => {
        reload.disabled = true;
        try {
          frame.contentWindow.location.replace("/");
        } catch {
          frame.src = "/";
        }
      });
      frame.addEventListener("load", () => { reload.disabled = false; });
    });
  }
}
