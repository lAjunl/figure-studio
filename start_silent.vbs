Set fso = CreateObject("Scripting.FileSystemObject")
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
Set shell = CreateObject("WScript.Shell")

pythonw = "D:\Program Files\Python313\pythonw.exe"
If Not fso.FileExists(pythonw) Then pythonw = "pythonw.exe"

shell.CurrentDirectory = scriptDir
shell.Run """" & pythonw & """ """ & scriptDir & "\main.py""", 0, False
