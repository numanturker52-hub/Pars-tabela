' PC Agent zamanlayici — gorunmez arka plan (konsol flasi yok)
Set fso = CreateObject("Scripting.FileSystemObject")
agentDir = fso.GetParentFolderName(WScript.ScriptFullName)
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = agentDir
sh.Run "pythonw """ & agentDir & "\agent.py"" --daemon", 0, False
