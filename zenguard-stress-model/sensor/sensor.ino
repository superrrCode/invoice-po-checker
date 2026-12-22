// Prints pulse, skin conductance, temperature and movement as CSV.
// Example wiring (analog sensors): pulse A0, GSR A1, LM35 A2, ADXL335 x/y/z A3-A5.
// Raw readings only. They are not yet scaled to the units in the WESAD dataset.
const unsigned long PERIOD_US = 15625;  // 64 samples per second
unsigned long nextSample;

void setup() {
  Serial.begin(115200);
  Serial.println("ms,pulse,gsr,temp_c,ax,ay,az");
  nextSample = micros();
}

void loop() {
  if ((long)(micros() - nextSample) < 0) return;
  nextSample += PERIOD_US;
  float tempC = analogRead(A2) * 500.0 / 1023.0;  // LM35 on a 5 V board
  Serial.print(millis()); Serial.print(',');
  Serial.print(analogRead(A0)); Serial.print(',');
  Serial.print(analogRead(A1)); Serial.print(',');
  Serial.print(tempC, 1); Serial.print(',');
  Serial.print(analogRead(A3)); Serial.print(',');
  Serial.print(analogRead(A4)); Serial.print(',');
  Serial.println(analogRead(A5));
}
