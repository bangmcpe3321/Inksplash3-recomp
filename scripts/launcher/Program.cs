using System.Diagnostics;
using System.Text;

// Stable public entry point. Generated game code is built privately, never shipped.
internal static class Program {
    [STAThread]
    static int Main(string[] args) {
        Console.OutputEncoding = new UTF8Encoding(false);
        try {
            if (args.Length > 0 && args[0] == "--import-content") return ContentImport.Run(args[1..]);
            string install = AppContext.BaseDirectory;
            if (args.Length == 0 && Environment.GetEnvironmentVariable("RECOMPLAUNCHER") != "1")
                return SetupWindow.Run(install);
            args = args.Where(a => a != "--cli").ToArray();
            string python = Path.Combine(install, "tools", "python", "python.exe");
            if (!File.Exists(python)) throw new IOException("This release is incomplete: tools/python/python.exe is missing. Extract the whole portable zip again.");
            var start = new ProcessStartInfo(python) { UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardOutput = true, RedirectStandardError = true };
            start.ArgumentList.Add("-I"); start.ArgumentList.Add("-B"); start.ArgumentList.Add("-u");
            start.ArgumentList.Add(Path.Combine(install, "source", "scripts", "launcher", "setup.py"));
            foreach (string arg in args) start.ArgumentList.Add(arg);
            start.Environment["INKSPLASH_INSTALL"] = install;
            start.Environment["INKSPLASH_ENTRY"] = Path.Combine(install, "Inksplash3.exe");
            using var child = Process.Start(start) ?? throw new IOException("Could not start the setup runtime.");
            var output = child.StandardOutput.BaseStream.CopyToAsync(Console.OpenStandardOutput());
            var error = child.StandardError.BaseStream.CopyToAsync(Console.OpenStandardError());
            child.WaitForExit(); Task.WaitAll(output,error); return child.ExitCode;
        } catch (Exception e) { Console.Error.WriteLine(e.Message); return 1; }
    }
}
