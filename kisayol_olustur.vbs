Set WshShell = CreateObject("WScript.Shell")
Set lnk = WshShell.CreateShortcut(WshShell.SpecialFolders("Desktop") & "\PC Agent.lnk")
lnk.TargetPath = "E:\Agent\PC Agent.bat"
lnk.WorkingDirectory = "E:\Agent"
lnk.Description = "PC Agent — grafik arayuz"
lnk.Save

Set lnk2 = WshShell.CreateShortcut(WshShell.SpecialFolders("Desktop") & "\PC Agent Zamanlayici.lnk")
lnk2.TargetPath = "E:\Agent\daemon.bat"
lnk2.WorkingDirectory = "E:\Agent"
lnk2.Description = "PC Agent arka plan zamanlayici"
lnk2.Save

WScript.Echo "Masaustu kisayollari guncellendi."
