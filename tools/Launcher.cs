// Inicializador do Locutor (compilado automaticamente para Locutor.exe com o csc do .NET Framework,
// que já vem no Windows). Abre o app sem janela de console; se ainda não instalou, roda o Instalar.bat.
using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

class LocutorLauncher
{
    [STAThread]
    static void Main()
    {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string pythonw = Path.Combine(root, @".venv\Scripts\pythonw.exe");
        string mainPy = Path.Combine(root, @"app\main.py");
        string marker = Path.Combine(root, @".venv\.instalado");
        var psi = new ProcessStartInfo { WorkingDirectory = root };
        if (File.Exists(pythonw) && File.Exists(marker))
        {
            psi.FileName = pythonw;
            psi.Arguments = "\"" + mainPy + "\"";
            psi.UseShellExecute = false;
        }
        else
        {
            psi.FileName = Path.Combine(root, "Instalar.bat");
            psi.UseShellExecute = true;
        }
        try { Process.Start(psi); }
        catch (Exception e)
        {
            MessageBox.Show("N\u00e3o consegui abrir o Locutor:\n\n" + e.Message, "Locutor",
                            MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }
}
