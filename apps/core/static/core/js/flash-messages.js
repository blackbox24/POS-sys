(() => {
    const stack = document.querySelector(".clario-alert-stack");
    if (!stack) return;

    stack.querySelectorAll(".clario-toast").forEach((toast) => {
        let timer;
        let dismissed = false;

        const dismiss = () => {
            if (dismissed) return;
            dismissed = true;
            window.clearTimeout(timer);
            toast.dataset.toastState = "closing";
            window.setTimeout(() => toast.remove(), 250);
        };

        toast.querySelector("[data-toast-dismiss]")?.addEventListener("click", dismiss);

        const timeout = Number(toast.dataset.autoDismiss);
        if (!Number.isFinite(timeout) || timeout <= 0) return;

        const scheduleDismiss = () => {
            window.clearTimeout(timer);
            if (dismissed || toast.matches(":hover") || toast.contains(document.activeElement)) return;
            timer = window.setTimeout(dismiss, timeout);
        };

        toast.addEventListener("mouseenter", () => window.clearTimeout(timer));
        toast.addEventListener("mouseleave", scheduleDismiss);
        toast.addEventListener("focusin", () => window.clearTimeout(timer));
        toast.addEventListener("focusout", () => window.requestAnimationFrame(scheduleDismiss));
        scheduleDismiss();
    });
})();
