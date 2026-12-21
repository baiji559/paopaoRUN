using System;
using System.IO;
using System.Text;
using System.Collections.Generic;
using System.Web.Script.Serialization;
using XbudSetup;

class SetupStateChecks
{
    static int passed;
    static string root, version, reportPath, connectionPath;
    static JavaScriptSerializer json = new JavaScriptSerializer();
    static void Check(bool value, string label)
    {
        if (!value) throw new Exception(label);
        passed++;
        Console.WriteLine("PASS " + label);
    }
    static void WriteReport(Dictionary<string, object> report)
    {
        File.WriteAllText(reportPath, json.Serialize(report), Encoding.UTF8);
    }
    static Dictionary<string, object> ReadReport()
    {
        return json.DeserializeObject(File.ReadAllText(reportPath, Encoding.UTF8)) as Dictionary<string, object>;
    }
    static bool Installed() { return SetupEnv.HasSuccessfulInstallation(root, version); }

    static int Main(string[] args)
    {
        Console.OutputEncoding = new UTF8Encoding(false);
        root = Path.GetFullPath(args[0]);version = args[1];
        Directory.CreateDirectory(root);
        reportPath = Path.Combine(root, "Runner", "data", "installation-result.json");
        connectionPath = Path.Combine(root, "Runner", "data", "connection.json");
        Check(!Installed(), "fresh computer opens installer");
        string install = Path.Combine(root, "Runner", version);
        Directory.CreateDirectory(Path.GetDirectoryName(reportPath));
        Directory.CreateDirectory(Path.Combine(install, "app"));
        File.WriteAllText(Path.Combine(install, "app", "bridge_server.py"), "test");
        File.WriteAllText(connectionPath, "{\"token\":\"test-local-token\",\"port\":38261}");
        Check(!Installed(), "partial extraction does not count as installed");
        var report = new Dictionary<string, object> {
            {"installed", true}, {"version", version}, {"root", root}
        };
        WriteReport(report);
        Check(!Installed(), "success report without local completion stays in installer");
        string[] files = {
            @"runtime\python.exe", @"runtime\pythonw.exe", @"runtime\python312.dll", @"runtime\python312.zip",
            @"app\bootstrap.py", @"app\bridge_server.py", @"app\runner_engine.py",
            @"app\assets\runner.apk", @"app\assets\ui-reader.apk",
            @"app\ocr_worker.ps1", @"app\assets\ocr-check.png"
        };
        foreach (string relative in files)
        {
            string path = Path.Combine(install, relative);
            Directory.CreateDirectory(Path.GetDirectoryName(path));File.WriteAllText(path, "test");
        }
        Check(!Installed(), "copied legacy report still requires installation");
        SetupEnv.RecordSuccessfulInstallation(root, version);
        Check(Installed(), "successful local deployment opens controller");
        string completeReport = File.ReadAllText(reportPath, Encoding.UTF8);
        report = ReadReport();report["computer_name"] = "another-computer";WriteReport(report);
        Check(!Installed(), "report copied from another computer is rejected");
        File.WriteAllText(reportPath, completeReport, Encoding.UTF8);
        report = ReadReport();report["user_sid"] = "another-local-user";WriteReport(report);
        Check(!Installed(), "report copied from another user is rejected");
        File.WriteAllText(reportPath, completeReport, Encoding.UTF8);
        report = ReadReport();report["root"] = Path.Combine(root, "other");WriteReport(report);
        Check(!Installed(), "relocated directory requires setup");
        File.WriteAllText(reportPath, completeReport, Encoding.UTF8);
        report = ReadReport();report["version"] = "0.0.0";WriteReport(report);
        Check(!Installed(), "old version requires setup");
        File.WriteAllText(reportPath, completeReport, Encoding.UTF8);
        string runtime = Path.Combine(install, "runtime", "pythonw.exe");File.Delete(runtime);
        Check(!Installed(), "missing runtime requires repair");File.WriteAllText(runtime, "test");
        string token = File.ReadAllText(connectionPath, Encoding.UTF8);File.WriteAllText(connectionPath, "{}");
        Check(!Installed(), "missing connection token requires setup");File.WriteAllText(connectionPath, token, Encoding.UTF8);
        File.WriteAllText(reportPath, "not-json");
        Check(!Installed(), "damaged report requires setup");
        File.WriteAllText(reportPath, completeReport, Encoding.UTF8);
        report = ReadReport();report["installed"] = false;WriteReport(report);
        bool rejected = false;
        try { SetupEnv.RecordSuccessfulInstallation(root, version); }
        catch (InvalidOperationException) { rejected = true; }
        Check(rejected && !Installed(), "failed bootstrap cannot create local completion marker");
        File.WriteAllText(reportPath, completeReport, Encoding.UTF8);
        Check(Installed(), "valid installation remains recognized after checks");

        // Old-version cleanup checks
        string runnerRoot = Path.Combine(root, "Runner");
        string old100 = Path.Combine(runnerRoot, "1.0.0");
        string old1314 = Path.Combine(runnerRoot, "1.3.14");
        string keepCustom = Path.Combine(runnerRoot, "custom-keep");
        string keepTemp = Path.Combine(runnerRoot, "temp");
        Directory.CreateDirectory(old100);
        Directory.CreateDirectory(old1314);
        Directory.CreateDirectory(keepCustom);
        Directory.CreateDirectory(keepTemp);
        File.WriteAllText(Path.Combine(old100, "old.txt"), "old");
        string roFile = Path.Combine(old1314, "readonly.txt");
        File.WriteAllText(roFile, "ro");
        File.SetAttributes(roFile, FileAttributes.ReadOnly);
        File.WriteAllText(Path.Combine(keepCustom, "note.txt"), "keep");
        File.WriteAllText(Path.Combine(keepTemp, "tmp.txt"), "tmp");

        string distDir = Path.Combine(root, "dist");
        Directory.CreateDirectory(distDir);
        string curExe = Path.Combine(distDir, "校园跑助手-一键部署-v" + version + "-直装版.exe");
        string oldExe1 = Path.Combine(distDir, "校园跑助手-一键部署-v1.3.14-直装版.exe");
        string oldExe2 = Path.Combine(distDir, "校园跑助手-一键部署-v1.3.5.exe");
        string otherExe = Path.Combine(distDir, "other-tool.exe");
        File.WriteAllText(curExe, "cur");
        File.WriteAllText(oldExe1, "old1");
        File.WriteAllText(oldExe2, "old2");
        File.WriteAllText(otherExe, "other");

        // Incomplete installation must refuse to clean old versions
        File.WriteAllText(reportPath, "{\"installed\":false}", Encoding.UTF8);
        List<string> skipped = SetupEnv.CleanupOldVersions(root, version, curExe);
        Check(skipped.Count == 0 && Directory.Exists(old1314) && File.Exists(oldExe1), "incomplete installation refuses to delete old versions");

        // Complete installation cleans old version dirs (even read-only) and old sibling installers only
        File.WriteAllText(reportPath, completeReport, Encoding.UTF8);
        List<string> cleaned = SetupEnv.CleanupOldVersions(root, version, curExe);
        Check(cleaned.Count >= 4 && !Directory.Exists(old100) && !Directory.Exists(old1314), "completed update deletes old Runner version directories");
        Check(!File.Exists(oldExe1) && !File.Exists(oldExe2), "completed update deletes old sibling installer executables");
        Check(Directory.Exists(install) && File.Exists(connectionPath) && Directory.Exists(keepCustom) && Directory.Exists(keepTemp) && File.Exists(curExe) && File.Exists(otherExe),
              "cleanup preserves current version, data, temp, custom folders, and current/unrelated executables");

        Console.WriteLine("SCENARIOS=" + passed);
        return 0;
    }
}
