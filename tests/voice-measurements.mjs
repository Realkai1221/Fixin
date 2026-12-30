import {test} from 'node:test'
import assert from 'node:assert/strict'
import {normalizeSpeech} from '../static/voice-measurements.js'

test('preserves the distinction between amplitude and peak-to-peak readings', () => {
  assert.equal(normalizeSpeech('At one kilohertz, two volts peak-to-peak reads four volts.'), 'At 1 kHz, 2 Vpp reads 4 V.')
  assert.equal(normalizeSpeech('发生器一千赫兹，设为两伏峰峰值，读到四伏峰峰值。'), '发生器1 kHz，设为2 Vpp，读到4 Vpp。')
  assert.equal(normalizeSpeech('two Vpp, 四V峰峰值, 2V peak-to-peak'), '2 Vpp, 4 Vpp, 2 Vpp')
  assert.equal(normalizeSpeech('2 volts peak to peak, 4 volts RMS'), '2 Vpp, 4 Vrms')
})

test('retains polarity, decimal places, SI prefixes and scale', () => {
  assert.equal(normalizeSpeech('negative zero point five zero millivolts, 1.20 microseconds per division'), '-0.50 mV, 1.20 µs/div')
  assert.equal(normalizeSpeech('负零点五毫安，五百毫伏每格，五十欧姆或一兆欧'), '-0.5 mA，500 mV/div，50 Ω或1 MΩ')
  assert.equal(normalizeSpeech('one thousand five hundred milli volts, one mega ohm'), '1500 mV, 1 MΩ')
  assert.equal(normalizeSpeech('三百零五毫安'), '305 mA')
  assert.equal(normalizeSpeech('Five hundred and thirty-two milliohms and one megohm'), '532 mΩ and 1 MΩ')
})

test('leaves unclear numbers, coded readings, prose and unsupported units intact', () => {
  for (const original of ['TBS1000B at 10X, 500 mV/div', 'two three volts', 'two million and five volts', '3 point 5 volts', '一百五伏', '1.2 Vpp', 'phase at three degrees', 'one secondhand probe', '十一点五分', 'one mhz', 'two ma', 'two a day', '一千瓦']) {
    assert.equal(normalizeSpeech(original), original)
  }
})

test('applies explicit prefix labels to the adjacent quantity only', () => {
  assert.equal(normalizeSpeech('peak-to-peak voltage of two volts, RMS voltage of one volt'),
    'peak-to-peak voltage of 2 Vpp, RMS voltage of 1 Vrms')
  assert.equal(normalizeSpeech('Peak to peak current reads ten milliamps, then five milliamps'),
    'Peak to peak current reads 10 mApp, then 5 mA')
  assert.equal(normalizeSpeech('每格五微秒，峰峰值是两伏，电压有效值为一伏，读数四伏。'),
    '每格5 µs/div，峰峰值是2 Vpp，电压有效值为1 Vrms，读数4 V。')
  assert.equal(normalizeSpeech('每格时间为十纳秒'), '每格时间为10 ns/div')
  assert.equal(normalizeSpeech('有效值：一毫伏，峰峰电压设为四伏峰峰值'),
    '有效值：1 mVrms，峰峰电压设为4 Vpp')
})

test('avoids guessing units from ambiguous, interrupted or conflicting labels', () => {
  for (const text of ['RMS voltage of two amps', 'peak to peak voltage of three', '峰峰值为两伏有效值',
    'RMS voltage of two volts peak-to-peak', '每格5 µs/div', '每格五伏/秒', '峰峰电压是三毫安']) {
    assert.equal(normalizeSpeech(text), text)
  }
  assert.equal(normalizeSpeech('RMS unknown, amplitude is two volts'), 'RMS unknown, amplitude is 2 V')
  assert.equal(normalizeSpeech('峰峰值不清楚，测得两伏。'), '峰峰值不清楚，测得2 V。')
})
