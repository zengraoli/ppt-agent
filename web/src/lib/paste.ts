/** Files pasted into a text box (screenshots, copied images, files copied in the file manager) are uploaded like dropped
 * files. When the clipboard also holds plain text (e.g. cells copied from Excel, which also puts a picture of the cells on
 * the clipboard) the paste stays a normal text paste. Returns the files to upload, or null to let the browser paste. */
export function pastedFiles(data: DataTransfer | null): File[] | null {
  if (!data) return null
  if (data.getData('text/plain').trim()) return null
  const files = [...data.files]
  if (!files.length) {
    for (const item of [...data.items]) {
      const f = item.kind === 'file' ? item.getAsFile() : null
      if (f) files.push(f)
    }
  }
  if (!files.length) return null
  return renamePasted(files)
}

let lastStamp = ''
let sameStamp = 0

/** Images without a name, or called image.png (what browsers give screenshots), become 粘贴的图片-HHMMSS.png. */
export function renamePasted(files: File[], now = new Date()): File[] {
  return files.map((f) => {
    if (f.name && !/^image\.(png|jpe?g|gif|webp|bmp)$/i.test(f.name)) return f
    const pad = (n: number) => String(n).padStart(2, '0')
    const stamp = `${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`
    sameStamp = stamp === lastStamp ? sameStamp + 1 : 1
    lastStamp = stamp
    const ext = (f.type.split('/')[1] || 'png').replace('jpeg', 'jpg')
    const name = `粘贴的图片-${stamp}${sameStamp > 1 ? `-${sameStamp}` : ''}.${ext}`
    return new File([f], name, { type: f.type || 'image/png', lastModified: f.lastModified })
  })
}
