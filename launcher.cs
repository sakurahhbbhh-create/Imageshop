using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

class Launcher {
    [STAThread]
    static void Main() {
        var dir = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "_internal");
        try {
            foreach (var file in new[] {
                "pythonw.exe", "python312.dll", "python312.zip", "python312._pth",
                "main.py", "version.txt", @"DLLs\_tkinter.pyd", @"Lib\PIL\Image.py",
                @"tcl\tcl8.6\init.tcl", @"tcl\tk8.6\tk.tcl"
            }) {
                if (!File.Exists(Path.Combine(dir, file))) {
                    MessageBox.Show("缺少 _internal\\" + file +
                        "。请将下载的 ZIP 完整解压，保留 ImageShop.exe 和同级的 _internal 文件夹，再重新打开。",
                        "ImageShop", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    return;
                }
            }
            var info = new ProcessStartInfo(Path.Combine(dir,"pythonw.exe"), "-E -s -B main.py");
            info.WorkingDirectory = dir;
            info.UseShellExecute = false;
            info.EnvironmentVariables["TCL_LIBRARY"] = Path.Combine(dir, @"tcl\tcl8.6");
            info.EnvironmentVariables["TK_LIBRARY"] = Path.Combine(dir, @"tcl\tk8.6");
            Process.Start(info);
        } catch (Exception e) {
            MessageBox.Show(e.Message, "ImageShop");
        }
    }
}
