import failureSoundUrl from '../assets/sounds/WrongLocation.wav'
import successSoundUrl from '../assets/sounds/ping.mp3'

export type ScannerSound = 'success' | 'failure'

const soundUrls: Record<ScannerSound, string> = {
  success: successSoundUrl,
  failure: failureSoundUrl,
}
const players: Partial<Record<ScannerSound, HTMLAudioElement>> = {}

function playerFor(sound: ScannerSound): HTMLAudioElement {
  if (typeof Audio === 'undefined') {
    throw new Error('Audio playback is unavailable in this browser.')
  }
  let player = players[sound]
  if (!player) {
    player = new Audio(soundUrls[sound])
    player.preload = 'auto'
    players[sound] = player
  }
  return player
}

export function prepareScannerSounds(): void {
  if (typeof Audio === 'undefined') return
  playerFor('success')
  playerFor('failure')
}

export async function playScannerSound(sound: ScannerSound): Promise<void> {
  const player = playerFor(sound)
  player.currentTime = 0
  await player.play()
}
