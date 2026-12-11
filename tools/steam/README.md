# Uploading Desktop Pests to Steam

The **Upload to Steam** workflow (Actions > Upload to Steam > Run workflow) exports the Windows build, marks it
as the Steam copy (so it never tries to update itself), and uploads it with Valve's `steamcmd`.

## One-time setup (yours to do; never paste these anywhere but GitHub's secret settings)

1. **A builder account.** In Steamworks, under Users & Permissions, add a separate Steam account that only has
   *Edit App Metadata* and *Publish App Changes To Steam* for Desktop Pests. Uploading with it keeps your main
   account's password out of the build machine.
2. **Log it in once on your PC** so Steam Guard trusts that login:
   - download steamcmd from Valve (https://developer.valvesoftware.com/wiki/SteamCMD), run
     `steamcmd +login <builder account> +quit`, and enter the Steam Guard code when asked;
   - this writes `steamcmd/config/config.vdf`.
3. **Add two repository secrets** (GitHub > Settings > Secrets and variables > Actions):
   - `STEAM_USERNAME`: the builder account's name;
   - `STEAM_CONFIG_VDF`: the file `config.vdf` encoded as base64. In PowerShell:
     `[Convert]::ToBase64String([IO.File]::ReadAllBytes("config.vdf")) | Set-Clipboard`
   If uploads later fail with a login error, Steam Guard has expired that login: repeat steps 2 and 3.
4. **Find the IDs** in Steamworks: the App ID, and the Windows depot ID (App Admin > SteamPipe > Depots).
   For a Playtest, use the Playtest app's own App ID and depot.

## Each upload

Run the workflow with the App ID, depot ID and a branch. `SetLive` only works on branches other than
`default`: upload to a branch such as `beta`, check it, then make it live on `default` yourself under
SteamPipe > Builds. Valve doesn't allow setting the default branch from a build machine.
