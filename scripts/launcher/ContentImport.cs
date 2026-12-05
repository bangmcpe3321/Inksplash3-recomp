using System.Security.Cryptography;
using System.Diagnostics;
using System.Text;
using System.Text.Json;
using LibHac.Common.Keys;
using LibHac.Fs;
using LibHac.FsSystem;
using LibHac.Tools.Es;
using LibHac.Tools.FsSystem;
using LibHac.Tools.FsSystem.NcaUtils;
using Path = System.IO.Path;

internal static class ContentImport {
    const ulong AppId = 0x0100c2500fc20000;
    static readonly IntegrityCheckLevel Integrity = IntegrityCheckLevel.ErrorOnInvalid;
    record Meta(ulong Title, uint Version, byte Kind, string Program, string Root);
    static string Required(Dictionary<string,string> args, string key) =>
        args.TryGetValue(key, out var value) && File.Exists(value) ? value : throw new IOException($"wrong-input {key.Replace("--", "").Replace("-keys", "")} Missing file. Choose the file dumped from your own console.");

    public static int Run(string[] args) {
        var options = args.Select(a => a.Split('=', 2)).ToDictionary(a => a[0], a => a.Length == 2 ? a[1] : "");
        string output = options["--out"];
        Directory.CreateDirectory(output);
        var keys = new KeySet();
        ExternalKeyReader.ReadKeyFile(keys, Required(options, "--prod-keys"), null, Required(options, "--title-keys"), null, null);
        // These keys are read only for this import, never printed or persisted.
        Meta Load(string path, string slot) {
            try {
            string root = Path.Combine(output, "archives", slot);
            Directory.CreateDirectory(root);
            using (var input = File.OpenRead(path)) {
                byte[] marker = new byte[4]; input.Position = 0x100; input.ReadExactly(marker);
                if (Encoding.ASCII.GetString(marker) == "HEAD") {
                    input.Position = 0x130; byte[] off = new byte[8]; input.ReadExactly(off);
                    long hfs = checked((long)BitConverter.ToUInt64(off));
                    var secure = Entries(input, hfs, true).Single(e => e.Name == "secure");
                    Extract(input, secure.Offset, true, root);
                } else Extract(input, 0, false, root);
            }
            foreach (string ticketPath in Directory.GetFiles(root, "*.tik")) {
                using var input = File.OpenRead(ticketPath);
                var ticket = new Ticket(input);
                byte[] key = ticket.GetTitleKey(keys);
                using var text = new MemoryStream(Encoding.ASCII.GetBytes(Convert.ToHexString(ticket.RightsId)+" = "+Convert.ToHexString(key)+"\n"));
                ExternalKeyReader.ReadTitleKeys(keys, text, null);
            }
            var metas = new List<Meta>();
            foreach (string pathNca in Directory.GetFiles(root, "*.cnmt.nca")) {
                using var storage = new LocalStorage(pathNca, FileAccess.Read);
                var nca = new Nca(keys, storage);
                string dir = pathNca + ".meta";
                nca.ExtractSection(NcaSectionType.Data, dir, Integrity, null);
                foreach (string cnmt in Directory.GetFiles(dir)) {
                    byte[] raw = File.ReadAllBytes(cnmt);
                    if (raw.Length < 0x30) throw new IOException("Truncated content metadata.");
                    ulong title = BitConverter.ToUInt64(raw); uint version = BitConverter.ToUInt32(raw, 8);
                    byte kind = raw[12]; int ext = BitConverter.ToUInt16(raw, 14), count = BitConverter.ToUInt16(raw, 16);
                    ulong application = kind is 0x81 or 0x82 ? BitConverter.ToUInt64(raw, 0x20) : title;
                    if (application != AppId) continue;
                    string? program = null;
                    for (int i = 0; i < count; i++) {
                        int at = checked(0x20 + ext + i*56);
                        if (at+56 > raw.Length) throw new IOException("Truncated content records.");
                        string file = Path.Combine(root, Convert.ToHexString(raw.AsSpan(at+32, 16)).ToLowerInvariant()+".nca");
                        if (raw[at+54] is not (1 or 2)) continue; // Program or Data only; no delta fragments.
                        if (!File.Exists(file)) throw new IOException("The package is missing required content. Use a full dump, not a delta update.");
                        using var f = File.OpenRead(file);
                        if (!SHA256.HashData(f).AsSpan().SequenceEqual(raw.AsSpan(at,32))) throw new IOException("Content checksum mismatch.");
                        if (program != null) throw new IOException("Multi-program content is not supported by this build.");
                        program = file;
                    }
                    if (program != null) metas.Add(new Meta(title, version, kind, program, root));
                }
            }
            byte wanted = slot == "base" ? (byte)0x80 : slot == "update" ? (byte)0x81 : (byte)0x82;
            return metas.Where(m => m.Kind == wanted).OrderByDescending(m => m.Version).FirstOrDefault() ?? throw new IOException("No complete Splatoon 3 content of the requested type found in this package.");
            } catch (Exception e) {
                throw new IOException($"wrong-input {(slot == "base" ? "game" : slot)} Could not import this package: {e.Message}");
            }
        }
        if (!options.ContainsKey("--addons-only")) {
        Meta baseMeta = Load(Required(options,"--game"), "base");
        if (baseMeta.Kind != 0x80 || baseMeta.Title != AppId) throw new IOException("wrong-input game Choose the Splatoon 3 base game for Game.");
        Meta update = Load(Required(options,"--update"), "update");
        if (update.Kind != 0x81 || update.Title != AppId+0x800 || update.Version != 2818048)
            throw new IOException("wrong-input update This build needs the full Splatoon 3 v12.0.0 update (version 2818048).");
        using (var baseStorage = new LocalStorage(baseMeta.Program, FileAccess.Read))
        using (var updateStorage = new LocalStorage(update.Program, FileAccess.Read)) {
            var baseNca = new Nca(keys, baseStorage); var patchNca = new Nca(keys, updateStorage);
            Console.WriteLine("progress 0.18 Extracting the update's executable files");
            patchNca.ExtractSection(NcaSectionType.Code, Path.Combine(output,"exefs"), Integrity, null);
            Console.WriteLine("progress 0.22 Merging the update with the base game");
            var fs = baseNca.OpenFileSystemWithPatch(patchNca, NcaSectionType.Data, Integrity);
            LibHac.Tools.FsSystem.FileSystemExtensions.Extract(fs, Path.Combine(output,"romfs"), null);
        }
        }
        string catalog = Path.Combine(output,"dlc","installed.tsv");
        var rows = File.Exists(catalog) ? File.ReadAllLines(catalog).Skip(1).Where(s => s.Length > 0).ToList() : new List<string>();
        foreach ((string slot, int expected) in new[] {("dlc1",100),("dlc2",101),("dlc3",102)}) {
            if (!options.TryGetValue("--"+slot,out string? path)) continue;
            Meta dlc = Load(path, slot);
            if (dlc.Kind != 0x82 || dlc.Title != AppId+0x1000+(ulong)expected) throw new IOException($"wrong-input {slot} Wrong add-on package for this row.");
            using var storage = new LocalStorage(dlc.Program, FileAccess.Read);
            var nca = new Nca(keys,storage);
            nca.ExtractSection(NcaSectionType.Data,Path.Combine(output,"dlc",expected.ToString(),"romfs"),Integrity,null);
            rows.RemoveAll(r => r.StartsWith(expected+" "));
            rows.Add($"{expected} {dlc.Title:x16} {dlc.Version}");
        }
        Directory.CreateDirectory(Path.Combine(output,"dlc"));
        File.WriteAllText(Path.Combine(output,"dlc","installed.tsv"),"Inksplash3-DLC-1\n"+string.Join("\n",rows)+"\n");
        Directory.Delete(Path.Combine(output,"archives"),true); // Only scratch created by this invocation.
        return 0;
    }
    record Entry(string Name, long Offset, long Size);
    static List<Entry> Entries(FileStream file, long start, bool hfs) {
        file.Position=start; byte[] header=new byte[16];file.ReadExactly(header);
        if (Encoding.ASCII.GetString(header,0,4)!=(hfs?"HFS0":"PFS0")) throw new IOException("Not a supported NSP/XCI container.");
        uint count=BitConverter.ToUInt32(header,4), size=BitConverter.ToUInt32(header,8);
        if (count>10000 || size>1024*1024) throw new IOException("Unreasonable package table.");
        int stride=hfs?64:24;byte[] records=new byte[checked((int)count*stride)],strings=new byte[size];
        file.ReadExactly(records);file.ReadExactly(strings);long data=file.Position;
        var entries=new List<Entry>();var names=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        for(int i=0;i<count;i++) {
            int at=i*stride;long off=checked((long)BitConverter.ToUInt64(records,at));long length=checked((long)BitConverter.ToUInt64(records,at+8));
            uint nameAt=BitConverter.ToUInt32(records,at+16);if(nameAt>=strings.Length)throw new IOException("Invalid package name.");
            int end=Array.IndexOf(strings,(byte)0,(int)nameAt);if(end<0)throw new IOException("Unterminated package name.");
            string name=new UTF8Encoding(false,true).GetString(strings,(int)nameAt,end-(int)nameAt);
            if(name.Length==0||name.Contains('/')||name.Contains('\\')||name.Contains(':')||name is "." or ".."||!names.Add(name))throw new IOException("Invalid or duplicate package file name.");
            if(off<0||length<0||off>file.Length-data-length)throw new IOException("Package extent outside file.");
            entries.Add(new Entry(name,checked(data+off),length));
        }
        return entries;
    }
    static void Extract(FileStream source,long start,bool hfs,string output) {
        foreach(var entry in Entries(source,start,hfs)) {
            if(!entry.Name.EndsWith(".nca")&&!entry.Name.EndsWith(".tik"))continue;
            // NCA and rights IDs have hex names. No arbitrary destination names are used.
            string stem=entry.Name.Split('.')[0];
            if(stem.Length!=32||!stem.All(Uri.IsHexDigit))throw new IOException("Invalid content file name.");
            Console.WriteLine("progress 0.1 Reading package content");
            source.Position=entry.Offset;using var target=new FileStream(Path.Combine(output,entry.Name),FileMode.CreateNew);
            byte[] block=new byte[1024*1024];long left=entry.Size;
            var last=Stopwatch.StartNew();
            while(left>0){int n=source.Read(block,0,(int)Math.Min(left,block.Length));if(n==0)throw new IOException("Truncated package.");target.Write(block,0,n);left-=n;
                if(last.Elapsed.TotalSeconds>10){Console.WriteLine("progress 0.1 Reading package content");last.Restart();}}
        }
    }
}
