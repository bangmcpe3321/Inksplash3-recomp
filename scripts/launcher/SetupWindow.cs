using System.Diagnostics;
using System.Drawing;
using System.Windows.Forms;

// Standalone front door. RecompLauncher --prepare/--data stays completely windowless.
internal sealed class SetupWindow : Form {
    readonly string install, data;
    readonly Dictionary<string,TextBox> paths = new();
    readonly TextBox log = new() { Multiline=true, ReadOnly=true, ScrollBars=ScrollBars.Vertical, Dock=DockStyle.Fill };
    readonly ProgressBar progress = new() { Dock=DockStyle.Bottom, Height=22 };
    readonly CheckBox license = new() { Text="I reviewed and accept Microsoft's C++ toolchain license terms (only needed without Visual Studio).", AutoSize=true };
    readonly Button prepare = new() { Text="Set Up", AutoSize=true };
    readonly Button play = new() { Text="Play", AutoSize=true };
    readonly Button cancel = new() { Text="Cancel Setup", AutoSize=true, Enabled=false };
    readonly Button skipTutorial = new() { Text="Skip Tutorial", AutoSize=true };
    readonly Button prepareShaders = new() { Text="Prepare Shaders", AutoSize=true };
    readonly PadNavigation navigation;
    readonly bool prebuilt;
    Process? child;
    SetupWindow(string root) {
        install=root; prebuilt=File.Exists(Path.Combine(root,"native-build.json"));
        data=Environment.GetEnvironmentVariable("RECOMPLAUNCHER_DATA") ?? Path.Combine(root,"recompdata");
        navigation=new PadNavigation(root);FormClosed+=(_,_)=>navigation.Dispose();
        Text="Inksplash3 — Setup and Play"; Width=900;Height=750;MinimumSize=new Size(700,560);
        var panel=new TableLayoutPanel { Dock=DockStyle.Fill, ColumnCount=3, RowCount=1, Padding=new Padding(14), AutoScroll=true };
        panel.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,160));panel.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));panel.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,155));
        Controls.Add(panel);
        var help=new Label { Text="Use your own Splatoon 3 v12.0.0 dump. NUP needs no keys. "+(prebuilt?"The native program is already built; setup imports your copy without a C++ compiler. ":"Developer source build: first setup can take hours. ")+"Controller: shoulders move focus, D-pad navigates, bottom button selects, right button goes back.", AutoSize=true, MaximumSize=new Size(800,90) };
        panel.Controls.Add(help,0,0);panel.SetColumnSpan(help,3);
        foreach(var pair in new[] {("game","Game (.nup/.nsp/.xci)"),("update","v12.0.0 update NSP"),("prod-keys","prod.keys"),("title-keys","title.keys"),
                                  ("dlc1","Battle Boosting Bonuses"),("dlc2","Inkopolis"),("dlc3","Side Order")}) {
            int row=panel.RowCount++;var field=new TextBox { Dock=DockStyle.Fill, AccessibleName=pair.Item2 };paths[pair.Item1]=field;
            var browse=new Button { Text="Choose File", AutoSize=true };
            browse.Click+=(_,_)=> {using var picker=new OpenFileDialog { Filter=pair.Item1.EndsWith("keys")?"Switch keys|*.keys":"Game packages|*.nup;*.nsp;*.xci",CheckFileExists=true };
                if(picker.ShowDialog(this)==DialogResult.OK)field.Text=picker.FileName;};
            panel.Controls.Add(new Label { Text=pair.Item2, AutoSize=true },0,row);panel.Controls.Add(field,1,row);panel.Controls.Add(browse,2,row);
        }
        var folder=new Button { Text="Choose Extracted Game Folder",AutoSize=true };
        folder.Click+=(_,_)=> { using var picker=new FolderBrowserDialog { Description="Choose the merged folder containing exefs and romfs",UseDescriptionForTitle=true };
            if(picker.ShowDialog(this)==DialogResult.OK)paths["game"].Text=picker.SelectedPath;};
        int extra=panel.RowCount++;panel.Controls.Add(folder,0,extra);panel.SetColumnSpan(folder,3);
        var terms=new LinkLabel { Text="Read Microsoft license terms",AutoSize=true };
        license.Visible=terms.Visible=!prebuilt;
        terms.LinkClicked+=(_,_)=>Process.Start(new ProcessStartInfo("https://visualstudio.microsoft.com/license-terms/") { UseShellExecute=true });
        extra=panel.RowCount++;panel.Controls.Add(license,0,extra);panel.SetColumnSpan(license,3);
        extra=panel.RowCount++;panel.Controls.Add(terms,0,extra);panel.SetColumnSpan(terms,3);
        var actions=new FlowLayoutPanel { AutoSize=true,Dock=DockStyle.Fill };
        var settings=new Button { Text="Settings and Controls",AutoSize=true };var quit=new Button { Text="Quit",AutoSize=true };
        actions.Controls.AddRange(new Control[]{prepare,play,cancel,settings,skipTutorial,prepareShaders,quit});
        extra=panel.RowCount++;panel.Controls.Add(actions,0,extra);panel.SetColumnSpan(actions,3);
        extra=panel.RowCount++;
        for(int row=0;row<extra;row++)panel.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        panel.RowStyles.Add(new RowStyle(SizeType.Percent,100));panel.Controls.Add(log,0,extra);panel.SetColumnSpan(log,3);
        Controls.Add(progress);
        void UpdateRequired(){bool encrypted=paths["game"].Text.EndsWith(".nsp",StringComparison.OrdinalIgnoreCase)||paths["game"].Text.EndsWith(".xci",StringComparison.OrdinalIgnoreCase);
            paths["update"].Enabled=encrypted;
            bool keys=encrypted||new[]{"dlc1","dlc2","dlc3"}.Any(k=>paths[k].Text.Length>0);
            paths["prod-keys"].Enabled=paths["title-keys"].Enabled=keys;}
        foreach(var key in new[]{"game","dlc1","dlc2","dlc3"})paths[key].TextChanged+=(_,_)=>UpdateRequired();UpdateRequired();
        prepare.Click+=async(_,_)=>await Execute(true);play.Click+=async(_,_)=>await Execute(false);
        prepareShaders.Click+=async(_,_)=>await Execute(false,false,true);
        skipTutorial.Click+=async(_,_)=> {
            if(MessageBox.Show(this,"Skip the opening tutorial for this save? Finish creating your character and close the game first. A backup is saved automatically; other progress is preserved.",
                "Skip Tutorial",MessageBoxButtons.YesNo,MessageBoxIcon.Question)==DialogResult.Yes)await Execute(false,true);
        };
        cancel.Click+=(_,_)=> { if(child is { HasExited:false })child.Kill(true); };
        settings.Click+=(_,_)=> { Directory.CreateDirectory(data);new SettingsWindow(data).ShowDialog(this); };
        quit.Click+=(_,_)=>Close();
        CancelButton=quit;
        FormClosing+=(_,e)=> { if(child is { HasExited:false }) {e.Cancel=true;log.AppendText("Cancel setup or quit the game before closing this window.\r\n");} };
        AcceptButton=prepare;
    }
    async Task Execute(bool setup, bool skip=false, bool shaders=false) {
        if(child is {HasExited:false})return;
        var start=new ProcessStartInfo(Path.Combine(install,"Inksplash3.exe")) {UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true};
        start.ArgumentList.Add("--cli");start.ArgumentList.Add("--data="+data);
        if(skip)start.ArgumentList.Add("--skip-tutorial");
        if(shaders)start.ArgumentList.Add("--prepare-shaders");
        if(setup){start.ArgumentList.Add("--prepare");if(!prebuilt)start.ArgumentList.Add("--source-build");foreach(var p in paths)if(p.Value.Enabled&&p.Value.Text.Trim().Length>0)start.ArgumentList.Add("--"+p.Key+"="+p.Value.Text.Trim());
            if(license.Checked)start.ArgumentList.Add("--accept-msvc-license");}
        prepare.Enabled=play.Enabled=skipTutorial.Enabled=prepareShaders.Enabled=false;cancel.Enabled=setup||shaders;
        try {
            child=Process.Start(start) ?? throw new IOException("Could not start the requested operation.");
            async Task Read(StreamReader input) { while(await input.ReadLineAsync() is { } line) {
                if(line.StartsWith("progress ") && double.TryParse(line.Split(' ',3)[1],System.Globalization.NumberStyles.Float,System.Globalization.CultureInfo.InvariantCulture,out double value))progress.Value=Math.Clamp((int)(value*100),0,100);
                log.AppendText(line+"\r\n");} }
            await Task.WhenAll(Read(child.StandardOutput),Read(child.StandardError),child.WaitForExitAsync());
            log.AppendText($"Finished with code {child.ExitCode}.\r\n");
        }catch(Exception e){log.AppendText(e.Message+"\r\n");}
        finally {child?.Dispose();child=null;prepare.Enabled=play.Enabled=skipTutorial.Enabled=prepareShaders.Enabled=true;cancel.Enabled=false;}
    }
    public static int Run(string install) {
        var start=new ProcessStartInfo(Path.Combine(install,"Inksplash3.exe")){UseShellExecute=false,CreateNoWindow=true};
        start.ArgumentList.Add("--cli");start.ArgumentList.Add("--init-settings");
        using(var init=Process.Start(start))init?.WaitForExit();
        Application.EnableVisualStyles();Application.Run(new SetupWindow(install));return 0;
    }
}

internal sealed class SettingsWindow : Form {
    public SettingsWindow(string data) {
        Text="Inksplash3 — Settings and Controls";Width=650;Height=500;
        var tabs=new TabControl { Dock=DockStyle.Fill };Controls.Add(tabs);
        var close=new Button { Text="Back",Dock=DockStyle.Bottom,DialogResult=DialogResult.Cancel };
        Controls.Add(close);CancelButton=close;
        var options=new TabPage("Video and Input");var layout=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=2,AutoScroll=true};options.Controls.Add(layout);tabs.TabPages.Add(options);
        string settingsFile=Path.Combine(data,"recomp_settings.ini");
        var choices=new Dictionary<string,string[]>{["TOTK_RES_SCALE"]=new[]{"0.67","0.8","0.9","1","1.5","2"},["TOTK_DYNRES"]=new[]{"0","1"},
            ["TOTK_FULLSCREEN"]=new[]{"auto","0","1"},["TOTK_MOUSE_SENS"]=new[]{"0.5","1","2","3","4","6"},["TOTK_GYRO"]=new[]{"0","1"},["TOTK_BACKGROUND_INPUT"]=new[]{"0","1"}};
        var current=File.Exists(settingsFile)?File.ReadAllLines(settingsFile):Array.Empty<string>();
        foreach(var option in choices){int row=layout.RowCount++;var pick=new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList,Width=180};pick.Items.AddRange(option.Value);
            string value=current.FirstOrDefault(l=>l.StartsWith(option.Key+"="))?.Split('=',2)[1]??option.Value[0];pick.SelectedItem=value;
            pick.SelectedIndexChanged+=(_,_)=>{var lines=File.Exists(settingsFile)?File.ReadAllLines(settingsFile).ToList():new List<string>();
                int i=lines.FindIndex(l=>l.StartsWith(option.Key+"="));string line=option.Key+"="+pick.SelectedItem;if(i>=0)lines[i]=line;else lines.Add(line);File.WriteAllLines(settingsFile,lines);};
            layout.Controls.Add(new Label{Text=option.Key.Replace("TOTK_","").Replace('_',' '),AutoSize=true},0,row);layout.Controls.Add(pick,1,row);}
        foreach(string name in new[]{"recomp_settings.ini","controls.ini"}) {
            var page=new TabPage(name);var edit=new TextBox { Multiline=true,ScrollBars=ScrollBars.Both,Dock=DockStyle.Fill,AcceptsReturn=true,AcceptsTab=true,Font=new Font(FontFamily.GenericMonospace,10) };
            string file=Path.Combine(data,name);if(File.Exists(file))edit.Text=File.ReadAllText(file);
            var save=new Button {Text="Save",Dock=DockStyle.Bottom};save.Click+=(_,_)=>File.WriteAllText(file,edit.Text);
            page.Controls.Add(edit);page.Controls.Add(save);tabs.TabPages.Add(page);
        }
    }
}
