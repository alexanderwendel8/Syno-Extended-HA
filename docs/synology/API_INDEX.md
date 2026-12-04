# Synology Web-API-Index

Automatisch erzeugt von `tools/fetch_synology_docs.py`. Jede `SYNO.*`-API mit Dokument und
PDF-Seiten; im Volltext nach `<!-- page N -->` springen.

## DSM Login Web API Guide

Volltext: [`text/dsm-login-web-api.md`](text/dsm-login-web-api.md)

| API | Seiten | auch erwähnt in |
|---|---|---|
| `SYNO.API.Info` | 2, 4–6, 10, 12, 14 | `file-station-api`, `download-station-web-api`, `surveillance-station-web-api`, `calendar-api` |
| `SYNO.FileStation` | 10 | `file-station-api` |
| `SYNO.VideoStation.Info` | 11, 15 |  |

## DSM Developer Guide 7 (Paketentwicklung)

Volltext: [`text/dsm-developer-guide-7.md`](text/dsm-developer-guide-7.md)

| API | Seiten | auch erwähnt in |
|---|---|---|
| `SYNO.App.TestAppInstance` | 87 |  |
| `SYNO.Core.System` | 91 |  |
| `SYNO.SDS.AdminCenter.Application` | 44–45 |  |
| `SYNO.SDS.AdminCenter.FileService.Main` | 44 |  |
| `SYNO.SDS.App.ExamplePackage` | 55–56 |  |
| `SYNO.SDS.App.ExamplePackage.Instance` | 54, 56 |  |
| `SYNO.SDS.App.ExamplePackage.ModalWindow` | 56 |  |
| `SYNO.SDS.App.ExamplePackage.Window` | 56 |  |
| `SYNO.SDS.App.FileStation3.Instance` | 126 |  |
| `SYNO.SDS.AppLaunch` | 44 |  |
| `SYNO.SDS.GitLab` | 159 |  |
| `SYNO.SDS.PersonalPhotoStation` | 44 |  |
| `SYNO.SDS.PhotoStation` | 44 |  |
| `SYNO.SDS.PkgManApp.Custom.JsonpLoader.load` | 74 |  |
| `SYNO.SDS.PkgManApp.Custom.useHook` | 75–76 |  |
| `SYNO.SDS.PkgManApp.Custom.useHook.props` | 75–76 |  |
| `SYNO.SDS.WordPress` | 130, 168 |  |
| `SYNO.SDS.XX.YY.Instance` | 183 |  |
| `SYNO.namespace` | 56–57 |  |

## File Station API Guide

Volltext: [`text/file-station-api.md`](text/file-station-api.md)

| API | Seiten | auch erwähnt in |
|---|---|---|
| `SYNO.FileSation.Search` | 88 |  |
| `SYNO.FileStation.BackgroundTask` | 2, 21, 107–108, 111 |  |
| `SYNO.FileStation.CheckPermission` | 2, 21, 66 |  |
| `SYNO.FileStation.Compress` | 2, 21, 98, 103–108, 110 |  |
| `SYNO.FileStation.CopyMove` | 2, 21, 87–90, 107–108, 110 |  |
| `SYNO.FileStation.CreateFolder` | 2, 9, 21, 81–82 | `dsm-login-web-api` |
| `SYNO.FileStation.Delete` | 2, 21, 91–94, 107–108, 110 |  |
| `SYNO.FileStation.DirSize` | 2, 21, 60–62 |  |
| `SYNO.FileStation.Download` | 2, 21, 28, 72 |  |
| `SYNO.FileStation.Extract` | 2, 21, 96–97, 99–100, 107–108, 110 |  |
| `SYNO.FileStation.Favorite` | 2, 21, 52–53, 55–57 |  |
| `SYNO.FileStation.Info` | 2, 9–10, 21–22 | `dsm-login-web-api` |
| `SYNO.FileStation.List` | 2, 13–14, 17, 21, 24, 26, 28, 32, 36, 44, 50, 54, 83, 85 | `dsm-login-web-api`, `calendar-api` |
| `SYNO.FileStation.MD5` | 2, 21, 63–65 |  |
| `SYNO.FileStation.Rename` | 2, 21, 84–85 |  |
| `SYNO.FileStation.Search` | 2, 21, 40, 42, 44, 46–47 |  |
| `SYNO.FileStation.Sharing` | 2, 21, 74, 76–79 |  |
| `SYNO.FileStation.Thumb` | 2, 21, 58–59 |  |
| `SYNO.FileStation.Upload` | 2, 21, 68, 70 |  |
| `SYNO.FileStation.VirtualFolder` | 2, 21, 48, 50 |  |

## Download Station Web API

Volltext: [`text/download-station-web-api.md`](text/download-station-web-api.md)

| API | Seiten | auch erwähnt in |
|---|---|---|
| `SYNO.DOWNLOAD.Task` | 44 |  |
| `SYNO.DownloadStation.BTSearch` | 3, 36–39, 44 |  |
| `SYNO.DownloadStation.Info` | 3, 16–17, 19 |  |
| `SYNO.DownloadStation.RSS.Feed` | 3, 13, 16, 34 |  |
| `SYNO.DownloadStation.RSS.Site` | 3, 13, 16, 32–33 |  |
| `SYNO.DownloadStation.Schedule` | 3, 13, 16, 20 |  |
| `SYNO.DownloadStation.Statistic` | 3, 13, 16, 31, 44 |  |
| `SYNO.DownloadStation.Task` | 3, 8–10, 13, 16, 21, 23–27, 44 |  |

## Surveillance Station Web API

Volltext: [`text/surveillance-station-web-api.md`](text/surveillance-station-web-api.md)

| API | Seiten | auch erwähnt in |
|---|---|---|
| `SYNO.API.Auth` | 2, 4, 7, 9, 24–25, 27–29, 31–33 | `dsm-login-web-api`, `dsm-developer-guide-7`, `file-station-api`, `download-station-web-api`, `virtual-machine-manager-api`, `calendar-api` |
| `SYNO.SS.Layout.Def.TYPE_1` | 316, 319 |  |
| `SYNO.SS.Layout.Def.TYPE_10` | 317, 319 |  |
| `SYNO.SS.Layout.Def.TYPE_13` | 317, 319 |  |
| `SYNO.SS.Layout.Def.TYPE_13_B` | 317, 319 |  |
| `SYNO.SS.Layout.Def.TYPE_16` | 317, 319 |  |
| `SYNO.SS.Layout.Def.TYPE_25` | 317, 319 |  |
| `SYNO.SS.Layout.Def.TYPE_36` | 317, 319 |  |
| `SYNO.SS.Layout.Def.TYPE_4` | 316, 319 |  |
| `SYNO.SS.Layout.Def.TYPE_49` | 317, 319 |  |
| `SYNO.SS.Layout.Def.TYPE_6` | 316, 319 |  |
| `SYNO.SS.Layout.Def.TYPE_64` | 317, 319 |  |
| `SYNO.SS.Layout.Def.TYPE_9` | 317, 319 |  |
| `SYNO.SS.Layout.Def.TYPE_CAMERA_GROUP` | 317, 319 |  |
| `SYNO.SS.Layout.Def.TYPE_SEQUENCE` | 317, 319 |  |
| `SYNO.Sur` | 344 |  |
| `SYNO.Surv` | 121 |  |
| `SYNO.Surve` | 345 |  |
| `SYNO.Surveil` | 138 |  |
| `SYNO.Surveilla` | 160 |  |
| `SYNO.Surveillance` | 252 |  |
| `SYNO.Surveillance.Camera` | 2 |  |
| `SYNO.Surveillance.Camera.Event` | 10, 73 |  |
| `SYNO.Surveillance.Event` | 2 |  |
| `SYNO.Surveillance.Info` | 2 |  |
| `SYNO.SurveillanceStati` | 92, 131, 335, 357 |  |
| `SYNO.SurveillanceStatio` | 164 |  |
| `SYNO.SurveillanceStation` | 28–29 |  |
| `SYNO.SurveillanceStation.ActionRule` | 13, 193, 196–198, 200–202 |  |
| `SYNO.SurveillanceStation.AddOns` | 146, 255–259, 262–265 |  |
| `SYNO.SurveillanceStation.Addons` | 14, 255 |  |
| `SYNO.SurveillanceStation.Alert` | 15, 266–269, 273, 275, 277–279 |  |
| `SYNO.SurveillanceStation.Alert.Setting` | 15, 281 |  |
| `SYNO.SurveillanceStation.Archiving.Pull` | 6, 19, 432, 434–435, 445–446, 449–451 |  |
| `SYNO.SurveillanceStation.AudioStream` | 2, 6 |  |
| `SYNO.SurveillanceStation.AxisAcsCt` | 342 |  |
| `SYNO.SurveillanceStation.AxisAcsCtrl` | 351 |  |
| `SYNO.SurveillanceStation.AxisAcsCtrler` | 16, 330–333, 337, 339, 341, 343, 345, 351, 353–355, 362–363 |  |
| `SYNO.SurveillanceStation.AxisAcsCtrler.Search` | 17, 365–366 |  |
| `SYNO.SurveillanceStation.CMS` | 12, 146–148, 150–155 |  |
| `SYNO.SurveillanceStation.CMS.GetDsStatus` | 12, 157, 159, 161–162 |  |
| `SYNO.SurveillanceStation.CMS.Sl` | 170 |  |
| `SYNO.SurveillanceStation.CMS.SlavedsList` | 5, 12, 171–172 |  |
| `SYNO.SurveillanceStation.CMS.SlavedsWizard` | 12, 169 |  |
| `SYNO.SurveillanceStation.Camera` | 3–9, 23, 25, 27–29, 33, 38, 41–42, 46, 55, 59–65, 67–70, 84, 89, 101, 435, 563 |  |
| `SYNO.SurveillanceStation.Camera.Event` | 73–77, 79–81 |  |
| `SYNO.SurveillanceStation.Camera.Group` | 10, 83, 85–86 |  |
| `SYNO.SurveillanceStation.Camera.Import` | 10, 87, 93 |  |
| `SYNO.SurveillanceStation.Camera.Save` | 70 |  |
| `SYNO.SurveillanceStation.Camera.Search` | 4, 18, 412–413 |  |
| `SYNO.SurveillanceStation.Camera.Status` | 4, 18, 397 |  |
| `SYNO.SurveillanceStation.Camera.Wizard` | 7, 10, 95–99 |  |
| `SYNO.SurveillanceStation.Device` | 3, 6 |  |
| `SYNO.SurveillanceStation.Di` | 368 |  |
| `SYNO.SurveillanceStation.DigitalOutput` | 17, 367, 369 |  |
| `SYNO.SurveillanceStation.Emap` | 2, 5, 13, 27, 29, 203, 208, 563 |  |
| `SYNO.SurveillanceStation.Emap.Image` | 5, 13, 27, 213 |  |
| `SYNO.SurveillanceStation.ExternalEvent` | 17, 370 |  |
| `SYNO.SurveillanceStation.ExternalRecording` | 11, 27, 29, 114 |  |
| `SYNO.SurveillanceStation.Face` | 7, 20, 502, 510–514, 516, 518, 520–521, 530–531, 534, 536, 538–539 |  |
| `SYNO.SurveillanceStation.Face.Result` | 7, 20, 541–542, 545–546, 548, 551, 554–555 |  |
| `SYNO.SurveillanceStation.HomeMode` | 5, 18, 414–415 |  |
| `SYNO.SurveillanceStation.IO` | 384 |  |
| `SYNO.SurveillanceStation.IOModule` | 17, 371–372, 378, 382, 385–387, 389–393 |  |
| `SYNO.SurveillanceStation.IOModule.Search` | 395 |  |
| `SYNO.SurveillanceStation.IOModuleSearch` | 18, 395 |  |
| `SYNO.SurveillanceStation.IVA` | 7, 19, 457, 466, 472–473 |  |
| `SYNO.SurveillanceStation.IVA.Recording` | 7, 19, 479, 482–483, 491 |  |
| `SYNO.SurveillanceStation.IVA.Report` | 7, 19, 475–476, 493 |  |
| `SYNO.SurveillanceStation.IVA.Tas` | 496 |  |
| `SYNO.SurveillanceStation.IVA.TaskGroup` | 7, 20, 493, 496–501 |  |
| `SYNO.SurveillanceStation.Info` | 2, 9, 27, 29, 35 |  |
| `SYNO.SurveillanceStation.License` | 6, 13, 189, 191 |  |
| `SYNO.SurveillanceStation.Log` | 4, 12, 178–179, 182, 184, 186–187 |  |
| `SYNO.SurveillanceStation.Notification` | 2, 4, 13, 27, 214–218 |  |
| `SYNO.SurveillanceStation.Notification.Email` | 7, 14, 243–244, 246 |  |
| `SYNO.SurveillanceStation.Notification.Filter` | 14, 247–248 |  |
| `SYNO.SurveillanceStation.Notification.PushService` | 14, 224–228 |  |
| `SYNO.SurveillanceStation.Notification.SMS` | 13, 219–220, 222, 224 |  |
| `SYNO.SurveillanceStation.Notification.SMS.Servi` | 251 |  |
| `SYNO.SurveillanceStation.Notification.SMS.ServiceProvider` | 14, 251, 253–254 |  |
| `SYNO.SurveillanceStation.Notification.Sche` | 237 |  |
| `SYNO.SurveillanceStation.Notification.Schedule` | 14, 229, 231–232, 235–237, 240, 242 |  |
| `SYNO.SurveillanceStation.PTZ` | 2, 4, 10, 27–29, 105–113, 563 |  |
| `SYNO.SurveillanceStation.PTZ.Patrol` | 4, 18, 405–407, 409–411 |  |
| `SYNO.SurveillanceStation.PTZ.Preset` | 4, 18, 399–400, 402–403 |  |
| `SYNO.SurveillanceStation.Recording` | 4–5, 7–8, 11, 27, 29, 115–116, 118–120, 123–129, 131–132, 559–560, 563 |  |
| `SYNO.SurveillanceStation.Recording.Bookmark` | 7, 21, 558–559 |  |
| `SYNO.SurveillanceStation.Recording.Ex` | 139 |  |
| `SYNO.SurveillanceStation.Recording.Export` | 11, 134–136, 139 |  |
| `SYNO.SurveillanceStation.Recording.Mount` | 12, 141 |  |
| `SYNO.SurveillanceStation.SnapShot` | 6, 15, 283–284, 287, 289–291, 296–302, 304–306 |  |
| `SYNO.SurveillanceStation.Stream` | 13, 192 |  |
| `SYNO.SurveillanceStation.Streaming` | 6 |  |
| `SYNO.SurveillanceStation.Transactions.Device` | 5, 18, 417 |  |
| `SYNO.SurveillanceStation.Transactions.Transac` | 5 |  |
| `SYNO.SurveillanceStation.Transactions.Transact` | 421 |  |
| `SYNO.SurveillanceStation.Transactions.Transaction` | 18, 421–422, 426–427, 429–431 |  |
| `SYNO.SurveillanceStation.VideoStream` | 2, 6 |  |
| `SYNO.SurveillanceStation.VideoStreaming` | 71 |  |
| `SYNO.SurveillanceStation.VisualStation` | 16, 307–311, 313–315, 321 |  |
| `SYNO.SurveillanceStation.VisualStation.Layout` | 16, 316, 320 |  |
| `SYNO.SurveillanceStation.VisualStation.Search` | 16, 323–326 |  |
| `SYNO.SurveillanceStation.YoutubeLive` | 6, 19, 453–455 |  |
| `SYNO.SurveillanceStationEvent.Recording` | 134 |  |
| `SYNO.XX` | 28 |  |
| `SYNO.XXX.YYY` | 23, 28 |  |

## Virtual Machine Manager API Guide

Volltext: [`text/virtual-machine-manager-api.md`](text/virtual-machine-manager-api.md)

| API | Seiten | auch erwähnt in |
|---|---|---|
| `SYNO.Virtualization.API` | 14–17, 19 |  |
| `SYNO.Virtualization.API.Guest` | 3, 6–9, 13, 18, 20, 22–23, 26, 28 |  |
| `SYNO.Virtualization.API.Guest.Action` | 3, 13, 24–26 |  |
| `SYNO.Virtualization.API.Guest.Image` | 3, 13, 26–27 |  |
| `SYNO.Virtualization.API.Host` | 3, 13, 17 |  |
| `SYNO.Virtualization.API.Network` | 3, 13, 15 |  |
| `SYNO.Virtualization.API.Storage` | 3, 13, 16 |  |
| `SYNO.Virtualization.API.Task` | 13 |  |
| `SYNO.Virtualization.API.Task.Info` | 3, 13–14, 22, 24, 27–28 |  |

## Synology Calendar API Guide

Volltext: [`text/calendar-api.md`](text/calendar-api.md)

| API | Seiten | auch erwähnt in |
|---|---|---|
| `SYNO.CAL.Event` | 2, 25 |  |
| `SYNO.Cal.Cal` | 2, 8–9, 18 |  |
| `SYNO.Cal.Contact` | 2, 77 |  |
| `SYNO.Cal.Event` | 13 |  |
| `SYNO.Cal.Setting` | 2, 60 |  |
| `SYNO.Cal.Timezone` | 2, 64 |  |
| `SYNO.Cal.Todo` | 2, 50 |  |
| `SYNO.Core.Sharing` | 19, 66 |  |
| `SYNO.ShareLink.Action` | 73 |  |
