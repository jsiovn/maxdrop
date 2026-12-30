# Security

## Supported versions

Only the latest released version of MaxDrop gets fixes. Blender updates it from the extension repository.

## Reporting a vulnerability

Please do not open a public issue for a security problem. Use **Report a vulnerability** on the
[Security tab](https://github.com/jsiovn/maxdrop/security/advisories/new) of the repository (GitHub's private
vulnerability reporting). Say which version of MaxDrop and of Blender you used and how to reproduce the problem;
a `.max` file that triggers it helps most, attached to the private report rather than posted anywhere public.

You should get an answer within a week. Once a fix is released, the advisory is published and credits you
unless you prefer otherwise.

## What MaxDrop does with a file

- It **reads** the `.max` file you choose and the texture, IES and proxy files (`.vrmesh`, `.cgeo`) it names, found as
  below. It never runs anything from a file: no MAXScript, no embedded code.
- It sends nothing anywhere. The only network request of the add-on is the **Check for Updates** button, which
  reads `https://jsiovn.github.io/maxdrop/index.json`.
- The paths of these files stored in a scene are untrusted. Only their file name is looked up: in the scene's folder, in
  `maps` or `textures` folders beside it, and in the texture search folders you set in the preferences. The stored
  path itself is opened only when it is a full path on a local drive and names a plain file; a network path
  (`\\server\share`), a device path, a relative path or one that climbs with `..` is never opened, and the search
  does not follow links or junctions.
- Importing a `.max` writes nothing. Importing a scene pack writes the unpacked scene, as below.

### Scene packs (`.zip`, `.rar`, `.7z`)

- **What is written, and where.** Only the `.max` you import and the pack's image, `.ies` and proxy files
  (`.vrmesh`, `.cgeo`) it names (all of them when its asset list cannot be read), into one new folder named after
  the archive: next to the archive, or inside the folder set under *Unpack Scene Packs Into* in the preferences.
  The folder is flat: a path stored in the archive never decides where a file goes, only its file name is used, and
  names that Windows or macOS cannot store, reserved device names and over-long names are refused. Files are
  written into a temporary folder beside the destination and renamed when complete; on any error that folder is
  removed. A folder without MaxDrop's marker file (`.maxdrop-pack.json`) is never written into, and MaxDrop removes
  only folders it created itself.
- **Proxy files of a pack** must start as their kind does, whatever their name says. One that does not, that is
  encrypted or stored in a way MaxDrop does not read, or that is too large is left out with a line in the report, as
  are all of them when the scene fits the limits only without; the scene is imported without them. So is one whose data
  is damaged, or that unpacks to more than a `.zip` declares: no more than the declared size is written, and nothing of
  it is kept (in a `.rar` unpacked by bsdtar some damage goes unnoticed; the file is then checked by its reader alone).
  A damaged scene, image or `.ies` ends the unpack, and so does a limit met or a failed write at any file.
- **What is never unpacked or run.** Everything else in a pack: scripts, programs, documents, other files. Links
  and other special files are refused. Nothing from a pack is executed or loaded as code. Limits on the number of
  files, the bytes really written, the time and the free disk space stop an archive that unpacks to far more than
  it claims.
- **Which programs may be started.** A `.zip` is read by Python's own `zipfile` module. For a `.rar` or `.7z`
  MaxDrop starts a program that is already installed, never one it brings: UnRAR (in the WinRAR folder), 7-Zip or
  bsdtar (`tar.exe` in the Windows system folder; `bsdtar` or `tar` in fixed folders such as `/usr/bin` or
  `/opt/homebrew/bin` on macOS and Linux). It is taken only from those fixed absolute paths or from the install
  folder the WinRAR and 7-Zip installers record, never from the current folder, `PATH` or the archive's folder, and
  only a native program, never a script. Versions before the vendor's fix of known path, link or memory safety
  problems on extraction are refused (UnRAR 7.23, 7-Zip 26.02, libarchive 3.8.8, also the `tar.exe` of Windows); a
  bsdtar of the operating system on macOS and Linux is accepted whatever version it prints, because distributions backport fixes without changing it. The
  program runs without a shell, with its own folder as working directory, a reduced environment, no input, a time
  limit and capped output. It unpacks into a private folder, and its result is checked file by file (plain files
  only, exactly the names asked for) before anything is moved into place.

## Known limits of this version

A `.max` file is a complex binary format. From version 0.0.4 MaxDrop's own reader reads everything it imports,
nodes, meshes, transforms and materials (and from 0.1.0 lights and cameras), and the IES and proxy files a scene names
are read by MaxDrop too; the parser inherited from io_scene_max is gone. What it guards against:

- **Sizes, offsets and indices** taken from the file are checked against the stream or the array they point into
  before anything is read or allocated: every sector of the compound file, every chunk against its parent, every
  record count against the bytes that hold it, every vertex and object index against its list.
- **Loops and depth:** sector chains, the directory tree, parents, references, controllers and look-at targets are
  checked for cycles; chunks nest at most 64 levels, controllers 32, texture-map graphs and material wrappers 8,
  and the code that recurses stays within these limits.
- **Counts:** at most 65,536 directory entries, 4 million chunks per level, 1 million references per object,
  1 million objects per scene, 100,000 records in its list of files, 64 million vertices and 128 million face
  corners per mesh, and a cap on the generated geometry of primitives, extrusions and modifiers; a compressed stream
  inflates to at most 4 GiB.
- **Proxy and IES files** are read under limits of their own: the offsets and counts of a `.vrmesh` or `.cgeo` are
  checked before the data they describe is read, a compressed part is inflated no further than they allow (hair
  in a `.cgeo`, which is dropped: at most 256 MiB), at most 65,536 frames in a file, 10 x 2^20 face corners of proxy
  meshes in a scene and 2 x 2^20 more of the previews that stand in for the meshes past them; an IES file of more than
  4 MiB is refused. Those two limits of a scene's proxies are the default: the import option *Proxies: All* lifts them
  on the user's word, and each file then has the limits of one mesh alone (above).
- **One kind of error:** anything malformed in the `.max` that stops its reading raises MaxFileError, and the import
  ends in "Not imported" with its message; a memory or recursion failure that slips past these checks is reported the
  same way. A proxy or IES file that cannot be read costs its own object or light beam and a line in the report; the
  rest of the scene is imported.

The `.max` reader is fuzzed: the plain test suite runs a fixed slice of mutated fixtures (and mutated scene packs) on
every change, and this version was run against 100,000 mutations of each `.max` fixture new in it (bits flipped, files
cut, chunk sizes and counts set to extremes, directory entries, FAT entries and sectors bent), each required to read,
be refused, or fail only in the material conversion the import already guards, within 5 seconds, with no worker process
going past 1 GB. The fixtures there were before 1.0.0 and those new in 1.4.0 had as many each, at that time; those
added from 1.0.1 to 1.3.0 are in the fixed slice alone. Fuzzing finds defects; it does not prove there are none. A
hostile file can still make Blender use a lot of memory or take long within those caps, and a defect can still stop the
import with a Python error.
Memory safety is Python's, so the realistic risk is a hang or a crash of that Blender session, not code execution:
treat files from unknown sources with the usual care and save your work before importing.

Scene packs are fuzzed the same way (central directory, local headers, names, sizes, flags, compression methods,
attributes, truncation): each must unpack into its own folder or be refused, never write outside it or leave a
staging folder behind, and the name rules are tested on random names. The readers of proxy files are not part of these
runs: the test suite gives each of them some thousand damaged files, which it must read or refuse.

A texture file found by its stored path is checked (a local drive, a plain file, no link or junction in the path)
when the scene is imported, and Blender opens it a moment later. Something that can already write into that
folder could swap the file for a link in between. This is an accepted risk: it needs a program already running on
your computer with access to that folder, and the window ends when the image is loaded.

MaxDrop's reader maps the `.max` file into memory read-only instead of copying it. If the file is truncated or
rewritten in place while an import reads it (another program writing it, a network share that drops), the
operating system can end the Blender process (SIGBUS on Linux and macOS, an in-page error on Windows) instead of
raising an error MaxDrop could report. This is an accepted risk: the mapping lives only while one import reads the
file and builds its objects. Copy a scene to a local disk before importing it if something else may change it
meanwhile.
