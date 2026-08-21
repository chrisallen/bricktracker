// Discover page - browse-without-searching, picking a result offers two
// inline actions: add to the owned-sets queue (reusing the exact same
// IMPORT_SET/BrickSetSocket queue mechanism as the Add Set page's own
// search-queue modal, Feature 1b) or add straight to the wishlist (a
// plain POST to the existing wishlist-add route, no metadata modal since
// wishlist add has none today either).
document.addEventListener("DOMContentLoaded", () => {
  const data = document.getElementById('discover-data');
  if (!data) return;

  window.brick_set_socket = new BrickSetSocket(
    'discover',
    data.dataset.path,
    data.dataset.namespace,
    {
      COMPLETE: data.dataset.msgComplete,
      FAIL: data.dataset.msgFail,
      IMPORT_SET: data.dataset.msgImportSet,
      LOAD_SET: data.dataset.msgLoadSet,
      PROGRESS: data.dataset.msgProgress,
      SET_LOADED: data.dataset.msgSetLoaded,
      MINIFIGURE_LOADED: data.dataset.msgMinifigureLoaded,
    },
    false,
    false
  );

  const modal = document.getElementById('discoverQueueModal');
  if (!modal) return;

  let pendingSet = null;

  modal.addEventListener('show.bs.modal', (event) => {
    const card = event.relatedTarget;
    pendingSet = card ? card.dataset.set : null;

    document.getElementById('discover-queue-modal-set').textContent = pendingSet || '';
    document.getElementById('discover-queue-modal-name').textContent = card ? card.dataset.name : '';

    // Reset the modal's own fields back to their initial server-rendered
    // state each time it opens, since the same DOM is reused across every
    // pick (matches Add Set's own queue modal behavior).
    document.querySelectorAll('#queue-metadata input[type="checkbox"]').forEach((input) => {
      input.checked = input.defaultChecked;
    });
    document.querySelectorAll('#queue-metadata select').forEach((select) => {
      select.selectedIndex = 0;
    });
    document.querySelectorAll('#queue-metadata input[type="text"], #queue-metadata textarea').forEach((input) => {
      input.value = '';
    });

    const boxArt = document.getElementById('queue-box-art');
    if (boxArt) {
      boxArt.checked = boxArt.defaultChecked;
    }
  });

  const confirmButton = document.getElementById('discover-queue-modal-confirm');
  if (confirmButton) {
    confirmButton.addEventListener('click', () => {
      if (!pendingSet || !window.brick_set_socket) return;

      const metadata = window.brick_set_socket.gather_metadata('queue');
      window.brick_set_socket.enqueue(pendingSet, metadata);

      const instance = bootstrap.Modal.getInstance(modal);
      if (instance) {
        instance.hide();
      }
    });
  }
});

// Called by rebrickable-search.js when a "Wishlist" button is clicked on a
// discover-mode result card. Exposed globally rather than duplicating the
// click-delegation rebrickable-search.js already owns for its results area.
window.discoverAddToWishlist = async (button) => {
  const card = button.closest('.rebrickable-search-result');
  const set = card ? card.dataset.set : null;
  if (!set) return;

  button.disabled = true;
  button.innerHTML = '<span class="spinner-border spinner-border-sm" aria-hidden="true"></span>';

  try {
    const formData = new URLSearchParams();
    formData.set('set', set);

    const response = await fetch('/wishes/add', {
      method: 'POST',
      body: formData,
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });

    if (!response.ok || response.url.includes('error=')) {
      throw new Error('request failed');
    }

    button.innerHTML = '<i class="ri-check-line"></i> Added';
    button.classList.remove('btn-outline-primary');
    button.classList.add('btn-success');
  } catch (error) {
    button.innerHTML = '<i class="ri-error-warning-line"></i> Failed';
    button.classList.remove('btn-outline-primary');
    button.classList.add('btn-danger');
    button.disabled = false;
  }
};
