// KachiCare Solutions Interactive Scripts

document.addEventListener("DOMContentLoaded", function () {
  // 1. Picture-in-Picture (PiP) Native Video Trigger & PiP Overlay Swap
  document.querySelectorAll("[data-pip-video-btn]").forEach((btn) => {
    btn.addEventListener("click", async function (e) {
      e.stopPropagation();
      const targetId = this.getAttribute("data-pip-video-btn");
      const videoEl = document.getElementById(targetId);
      if (!videoEl) return;

      try {
        if (document.pictureInPictureElement) {
          await document.exitPictureInPicture();
        } else if (videoEl.requestPictureInPicture) {
          await videoEl.play();
          await videoEl.requestPictureInPicture();
        }
      } catch (err) {
        console.warn("Native PiP unavailable:", err);
      }
    });
  });

  // Swap PiP thumbnail into main carousel slide on click
  document.querySelectorAll(".pip-floating-box").forEach((pipBox) => {
    pipBox.addEventListener("click", function () {
      const carouselId = this.getAttribute("data-carousel-target");
      const slideIndex = parseInt(this.getAttribute("data-slide-to") || "1", 10);
      const carouselEl = document.getElementById(carouselId);
      if (carouselEl && window.bootstrap) {
        const instance = bootstrap.Carousel.getOrCreateInstance(carouselEl);
        instance.to(slideIndex);
      }
    });
  });

  // 2. Live Paystack NUBAN Bank Account Verification in Admin Settings
  const acctInput = document.getElementById("account_number");
  const bankSelect = document.getElementById("bank_code");
  const acctNameInput = document.getElementById("account_name");
  const resolveStatus = document.getElementById("resolve_status");

  async function triggerBankResolve() {
    if (!acctInput || !bankSelect || !acctNameInput) return;
    const acct = acctInput.value.trim();
    const bank = bankSelect.value.trim();

    if (acct.length === 10 && bank) {
      if (resolveStatus) {
        resolveStatus.innerHTML = '<span class="text-info fw-semibold">Verifying account via Paystack...</span>';
      }
      try {
        const res = await fetch(`/api/resolve-bank?account_number=${encodeURIComponent(acct)}&bank_code=${encodeURIComponent(bank)}`);
        const data = await res.json();
        if (data.ok) {
          acctNameInput.value = data.account_name;
          if (resolveStatus) {
            resolveStatus.innerHTML = `<span class="text-success fw-semibold"><i class="bi bi-check-circle-fill me-1"></i>Verified: ${data.account_name}</span>`;
          }
        } else if (resolveStatus) {
          resolveStatus.innerHTML = `<span class="text-warning fw-semibold">${data.message}</span>`;
        }
      } catch (e) {
        if (resolveStatus) {
          resolveStatus.innerHTML = '<span class="text-danger">Network error verifying account.</span>';
        }
      }
    }
  }

  if (acctInput && bankSelect) {
    acctInput.addEventListener("input", triggerBankResolve);
    bankSelect.addEventListener("change", triggerBankResolve);
  }
});
