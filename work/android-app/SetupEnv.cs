using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Security.Principal;
using System.Web.Script.Serialization;
using Microsoft.Win32;

namespace XbudSetup
{
    public static class SetupEnv
    {
        public static string JsonEscape(string s)
        {
            if (s == null) return "";
            var sb = new StringBuilder(s.Length + 8);
            foreach (char ch in s)
            {
                switch (ch)
                {
                    case '\\': sb.Append("\\\\"); break;
                    case '"': sb.Append("\\\""); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': sb.Append("\\r"); break;
                    case '\t': sb.Append("\\t"); break;
                    default:
                        if (ch < 32) sb.AppendFormat("\\u{0:x4}", (int)ch);
                        else sb.Append(ch);
                        break;
                }
            }
            return sb.ToString();
        }

        static Dictionary<string, object> ReadJsonObject(string path)
        {
            if (!File.Exists(path)) return null;
            return new JavaScriptSerializer().DeserializeObject(File.ReadAllText(path, Encoding.UTF8)) as Dictionary<string, object>;
        }

        public static bool HasSuccessfulInstallation(string baseRoot, string version)
        {
            try
            {
                string data = Path.Combine(baseRoot, "Runner", "data");
                var report = ReadJsonObject(Path.Combine(data, "installation-result.json"));
                object value;
                if (report == null || !report.TryGetValue("installed", out value) || !(value is bool) || !(bool)value) return false;
                if (!report.TryGetValue("version", out value) || Convert.ToString(value) != version) return false;
                if (!report.TryGetValue("root", out value) ||
                    !string.Equals(Path.GetFullPath(Convert.ToString(value)).TrimEnd('\\'), Path.GetFullPath(baseRoot).TrimEnd('\\'), StringComparison.OrdinalIgnoreCase)) return false;
                if (!report.TryGetValue("computer_name", out value) ||
                    !string.Equals(Convert.ToString(value), Environment.MachineName, StringComparison.OrdinalIgnoreCase)) return false;
                using (WindowsIdentity identity = WindowsIdentity.GetCurrent())
                {
                    if (identity.User == null || !report.TryGetValue("user_sid", out value) || Convert.ToString(value) != identity.User.Value) return false;
                }
                string install = Path.Combine(baseRoot, "Runner", version);
                string[] required = {
                    @"runtime\python.exe", @"runtime\pythonw.exe", @"runtime\python312.dll", @"runtime\python312.zip",
                    @"app\bootstrap.py", @"app\bridge_server.py", @"app\runner_engine.py",
                    @"app\assets\runner.apk", @"app\assets\ui-reader.apk", @"app\assets\xiaobudian.apk",
                    @"app\ocr_worker.ps1", @"app\assets\ocr-check.png"
                };
                foreach (string file in required)
                {
                    if (!File.Exists(Path.Combine(install, file))) return false;
                }
                var connection = ReadJsonObject(Path.Combine(data, "connection.json"));
                return connection != null && connection.TryGetValue("token", out value) && !string.IsNullOrWhiteSpace(Convert.ToString(value));
            }
            catch
            {
                // An incomplete or copied deployment should open the installer.
                return false;
            }
        }

        public static void RecordSuccessfulInstallation(string baseRoot, string version)
        {
            string path = Path.Combine(baseRoot, "Runner", "data", "installation-result.json");
            var report = ReadJsonObject(path);
            object value;
            if (report == null || !report.TryGetValue("installed", out value) || !(value is bool) || !(bool)value ||
                !report.TryGetValue("version", out value) || Convert.ToString(value) != version)
            {
                throw new InvalidOperationException("部署尚未全部成功，请重新完成安装。");
            }
            report["computer_name"] = Environment.MachineName;
            using (WindowsIdentity identity = WindowsIdentity.GetCurrent())
            {
                if (identity.User == null) throw new InvalidOperationException("无法确认本机安装用户。");
                report["user_sid"] = identity.User.Value;
            }
            report["completed_at_utc"] = DateTime.UtcNow.ToString("o");
            File.WriteAllText(path, new JavaScriptSerializer().Serialize(report), Encoding.UTF8);
        }

        public static bool IsValidMuMuRoot(string path)
        {
            if (string.IsNullOrWhiteSpace(path)) return false;
            try
            {
                return File.Exists(Path.Combine(path, "nx_main", "mumu-cli.exe"));
            }
            catch
            {
                return false;
            }
        }

        public static string SelectDefaultBaseRoot()
        {
            string legacy = @"E:\AndroidLab\Xiaobudian";
            try
            {
                if (Directory.Exists(Path.Combine(legacy, "Runner")) || IsValidMuMuRoot(Path.Combine(legacy, "MuMu")))
                {
                    return legacy;
                }
            }
            catch { }

            try
            {
                foreach (DriveInfo drive in DriveInfo.GetDrives())
                {
                    if (drive.DriveType == DriveType.Fixed && drive.IsReady)
                    {
                        string root = drive.RootDirectory.FullName;
                        if (!root.StartsWith("C:", StringComparison.OrdinalIgnoreCase) && drive.AvailableFreeSpace > 2L * 1024 * 1024 * 1024)
                        {
                            return Path.Combine(root, "CampusRunner");
                        }
                    }
                }
            }
            catch { }

            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "CampusRunner");
        }

        private static string TryReadJsonField(string filePath, string fieldName)
        {
            try
            {
                if (!File.Exists(filePath)) return null;
                string raw = File.ReadAllText(filePath, Encoding.UTF8);
                string key = "\"" + fieldName + "\"";
                int idx = raw.IndexOf(key, StringComparison.Ordinal);
                if (idx < 0) return null;
                int colon = raw.IndexOf(':', idx + key.Length);
                if (colon < 0) return null;
                int q1 = raw.IndexOf('"', colon + 1);
                if (q1 < 0) return null;
                var sb = new StringBuilder();
                for (int i = q1 + 1; i < raw.Length; i++)
                {
                    char c = raw[i];
                    if (c == '\\' && i + 1 < raw.Length)
                    {
                        sb.Append(raw[++i]);
                    }
                    else if (c == '"')
                    {
                        return sb.ToString();
                    }
                    else
                    {
                        sb.Append(c);
                    }
                }
            }
            catch { }
            return null;
        }

        private static string NormalizeMuMuCandidate(string rawPath)
        {
            if (string.IsNullOrWhiteSpace(rawPath)) return null;
            string p = rawPath.Trim().Trim('"');
            int comma = p.LastIndexOf(',');
            if (comma > 2 && p.IndexOf(".exe", StringComparison.OrdinalIgnoreCase) > 0)
            {
                p = p.Substring(0, comma).Trim();
            }
            if (File.Exists(p)) p = Path.GetDirectoryName(p);
            if (string.IsNullOrEmpty(p)) return null;
            if (IsValidMuMuRoot(p)) return p;
            string parent = Path.GetDirectoryName(p);
            if (IsValidMuMuRoot(parent)) return parent;
            string grand = parent != null ? Path.GetDirectoryName(parent) : null;
            if (IsValidMuMuRoot(grand)) return grand;
            return null;
        }

        public static string DetectMuMuRoot(string preferredBase)
        {
            var candidates = new List<string>();
            if (!string.IsNullOrWhiteSpace(preferredBase))
            {
                string saved = TryReadJsonField(Path.Combine(preferredBase, "Runner", "data", "config.json"), "mumu_root");
                if (!string.IsNullOrWhiteSpace(saved)) candidates.Add(saved);
                candidates.Add(Path.Combine(preferredBase, "MuMu"));
            }
            candidates.Add(@"E:\AndroidLab\Xiaobudian\MuMu");

            // Check running processes
            try
            {
                foreach (Process proc in Process.GetProcesses())
                {
                    try
                    {
                        if (proc.ProcessName.IndexOf("MuMu", StringComparison.OrdinalIgnoreCase) >= 0)
                        {
                            string found = NormalizeMuMuCandidate(proc.MainModule.FileName);
                            if (found != null) return found;
                        }
                    }
                    catch { }
                }
            }
            catch { }

            // Check Windows Uninstall registry keys
            RegistryKey[] hives = new[] { Registry.LocalMachine, Registry.CurrentUser };
            string[] subKeys = new[]
            {
                @"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
                @"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"
            };
            foreach (RegistryKey hive in hives)
            {
                foreach (string sub in subKeys)
                {
                    try
                    {
                        using (RegistryKey rk = hive.OpenSubKey(sub))
                        {
                            if (rk == null) continue;
                            foreach (string name in rk.GetSubKeyNames())
                            {
                                try
                                {
                                    using (RegistryKey appKey = rk.OpenSubKey(name))
                                    {
                                        if (appKey == null) continue;
                                        string disp = appKey.GetValue("DisplayName") as string ?? "";
                                        if (disp.IndexOf("MuMu", StringComparison.OrdinalIgnoreCase) >= 0 ||
                                            name.IndexOf("MuMu", StringComparison.OrdinalIgnoreCase) >= 0)
                                        {
                                            string loc = NormalizeMuMuCandidate(appKey.GetValue("InstallLocation") as string);
                                            if (loc != null) candidates.Add(loc);
                                            string ico = NormalizeMuMuCandidate(appKey.GetValue("DisplayIcon") as string);
                                            if (ico != null) candidates.Add(ico);
                                            string uninst = NormalizeMuMuCandidate(appKey.GetValue("UninstallString") as string);
                                            if (uninst != null) candidates.Add(uninst);
                                        }
                                    }
                                }
                                catch { }
                            }
                        }
                    }
                    catch { }
                }
            }

            // Check common install paths across fixed drives
            string[] relDirs = new[]
            {
                @"Program Files\Netease\MuMuPlayer-12.0",
                @"Program Files\Netease\MuMu Player 12",
                @"Program Files\Netease\MuMuPlayerGlobal-12.0",
                @"Program Files (x86)\Netease\MuMuPlayer-12.0",
                @"Program Files (x86)\Netease\MuMu Player 12",
                @"Netease\MuMuPlayer-12.0",
                @"Netease\MuMu Player 12",
                @"MuMuPlayer-12.0",
                @"MuMu Player 12",
                @"MuMu",
                @"AndroidLab\Xiaobudian\MuMu"
            };
            try
            {
                foreach (DriveInfo drive in DriveInfo.GetDrives())
                {
                    if (drive.DriveType == DriveType.Fixed && drive.IsReady)
                    {
                        foreach (string rel in relDirs)
                        {
                            candidates.Add(Path.Combine(drive.RootDirectory.FullName, rel));
                        }
                    }
                }
            }
            catch { }

            foreach (string c in candidates)
            {
                string norm = NormalizeMuMuCandidate(c);
                if (norm != null) return norm;
            }
            return "";
        }
    }
}
