import asyncio
import re
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from bleak import BleakScanner, BleakClient

class BLEApp:
    def __init__(self, root):
        self.root = root
        self.root.title("BLE Scanner & Connector")
        self.root.geometry("480x620")
        self.devices = {}
        self.client = None
        # Async loop runs in background thread
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        self._build_ui()

    def _build_ui(self):
        ttk.Label(self.root, text="Discovered Devices").pack(pady=5)
        self.listbox = tk.Listbox(self.root, height=12, width=55)
        self.listbox.pack(padx=10, pady=5)

        ttk.Label(self.root, text="PIN/Passkey (if prompted by OS)").pack()
        self.pin_entry = ttk.Entry(self.root, width=30, show="*")
        self.pin_entry.pack(pady=2)

        self.action_btn = ttk.Button(self.root, text="Scan", command=self.start_scan)
        self.action_btn.pack(pady=5)

        self.status = ttk.Label(self.root, text="Ready", foreground="blue")
        self.status.pack(pady=5)

        self.weight_var = tk.StringVar(value="-- kg")
        ttk.Label(self.root, text="Live Weight").pack()
        ttk.Label(self.root, textvariable=self.weight_var, font=("Helvetica", 28, "bold"), foreground="#00aa00").pack(pady=4)

        ttk.Label(self.root, text="Data Log").pack()
        frame = ttk.Frame(self.root)
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        self.log_box = tk.Text(frame, height=10, state="disabled", wrap="word", bg="#1e1e1e", fg="#d4d4d4", font=("Courier", 9))
        scrollbar = ttk.Scrollbar(frame, command=self.log_box.yview)
        self.log_box.config(yscrollcommand=scrollbar.set)
        self.log_box.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def _ui_update(self, func, *args, **kwargs):
        self.root.after(0, func, *args, **kwargs)

    def start_scan(self):
        self.listbox.delete(0, tk.END)
        self.devices.clear()
        self.action_btn.config(state="disabled")
        self.status.config(text="Scanning...", foreground="orange")
        asyncio.run_coroutine_threadsafe(self._scan(), self.loop)

    async def _scan(self):
        try:
            devices = await BleakScanner.discover(timeout=5.0)
            self._ui_update(self._handle_scan, devices)
        except Exception as e:
            self._ui_update(self.status.config, {"text": f"Error: {e}", "foreground": "red"})
            self._ui_update(self.action_btn.config, {"state": "normal"})

    def _handle_scan(self, devices):
        for d in devices:
            name = d.name or "Unknown"
            self.devices[name] = d.address
            self.listbox.insert(tk.END, f"{name.ljust(20)} | {d.address}")
        self.status.config(text=f"Found {len(devices)} devices. Select & Connect.", foreground="green")
        self.action_btn.config(state="normal", text="Connect", command=self.connect_device)

    def connect_device(self):
        sel = self.listbox.curselection()
        if not sel:
            messagebox.showwarning("Select Device", "Please select a device first.")
            return
        name = self.listbox.get(sel[0]).split(" | ")[0].strip()
        addr = self.devices[name]
        self.action_btn.config(state="disabled")
        self.status.config(text="Connecting...", foreground="orange")
        asyncio.run_coroutine_threadsafe(self._connect(addr), self.loop)

    async def _connect(self, addr):
        try:
            self.client = BleakClient(addr)
            await self.client.connect()
            self._ui_update(self._on_connected)
        except Exception as e:
            self._ui_update(self.status.config, {"text": f"Failed: {e}", "foreground": "red"})
            self._ui_update(self.action_btn.config, {"state": "normal"})

    def _log(self, msg):
        from datetime import datetime
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        def _append():
            self.log_box.config(state="normal")
            self.log_box.insert(tk.END, f"[{ts}] {msg}\n")
            self.log_box.see(tk.END)
            self.log_box.config(state="disabled")
        self._ui_update(_append)

    def _on_connected(self):
        self.status.config(text="Connected", foreground="green")
        self.action_btn.config(state="normal", text="Disconnect", command=self.disconnect_device)
        asyncio.run_coroutine_threadsafe(self._subscribe_all(), self.loop)

    async def _subscribe_all(self):
        for service in self.client.services:
            for char in service.characteristics:
                if "notify" in char.properties or "indicate" in char.properties:
                    try:
                        await self.client.start_notify(char.uuid, self._on_notify)
                        self._log(f"Subscribed: {char.uuid}")
                    except Exception as e:
                        self._log(f"Skip {char.uuid}: {e}")

    def _on_notify(self, sender, data: bytearray):
        try:
            text = data.decode("utf-8").strip()
        except Exception:
            text = data.hex()
        self._log(f"{sender}: {text}")
        m = re.search(r"([-+]?\d+\.\d+)\s*(kg|g|lb)", text, re.IGNORECASE)
        if m:
            self._ui_update(self.weight_var.set, f"{m.group(1)} {m.group(2)}")

    def disconnect_device(self):
        if self.client and self.client.is_connected:
            self.action_btn.config(state="disabled")
            self.status.config(text="Disconnecting...", foreground="orange")
            asyncio.run_coroutine_threadsafe(self._disconnect(), self.loop)

    async def _disconnect(self):
        if self.client:
            try:
                for service in self.client.services:
                    for char in service.characteristics:
                        if "notify" in char.properties or "indicate" in char.properties:
                            await self.client.stop_notify(char.uuid)
            except Exception:
                pass
            await self.client.disconnect()
        self._ui_update(self._on_disconnected)

    def _on_disconnected(self):
        self.status.config(text="Disconnected", foreground="blue")
        self.action_btn.config(state="normal", text="Scan", command=self.start_scan)

if __name__ == "__main__":
    root = tk.Tk()
    BLEApp(root)
    root.mainloop()