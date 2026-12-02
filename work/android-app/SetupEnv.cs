using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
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
