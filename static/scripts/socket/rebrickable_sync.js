// Rebrickable sync socket
class BrickRebrickableSyncSocket extends BrickSocket {
    constructor(id, path, namespace, messages) {
        super(id, path, namespace, messages);

        this.html_button = document.getElementById(id);

        if (this.html_button) {
            this.html_button.addEventListener("click", ((bricksocket) => () => {
                bricksocket.execute();
            })(this));
        }

        this.setup();
    }

    // Execute the sync
    execute() {
        if (!this.disabled && this.socket !== undefined && this.socket.connected) {
            this.toggle(false);
            this.clear();
            this.spinner(true);

            this.socket.emit(this.messages.SYNC_REBRICKABLE, {});
        }
    }

    // Toggle clicking on the button, or sending events
    toggle(enabled) {
        super.toggle(enabled);

        if (this.html_button) {
            this.html_button.disabled = !enabled;
        }
    }
}
