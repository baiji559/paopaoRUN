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
            @"app\assets\runner.apk", @"app\assets\ui-reader.apk", @"app\assets\xiaobudian.apk",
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
        Console.WriteLine("SCENARIOS=" + passed);
        return 0;
    }
}
