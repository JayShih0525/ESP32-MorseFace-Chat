#include <WiFi.h>

// ESP32 is only an input device.
// It does NOT store users, chat rooms, messages, encode rules, or decode rules.
// NEW DESIGN:
// ESP32 connects TO the computer TCP server, so the computer can automatically
// know which ESP32 IPs are online and show them in the website dropdown.

const char* WIFI_SSID = "Jay Shih";
const char* WIFI_PASSWORD = "12345678";

// Change this to your computer's LAN IP address.
// Example on Mac: System Settings -> Wi-Fi -> Details -> IP Address
// Put your computer / Mac LAN IP here.
// Example from your screenshot: 172.20.10.3
// Mac command: ipconfig getifaddr en0
const char* TCP_SERVER_IP_TEXT = "172.20.10.3";
const uint16_t TCP_SERVER_PORT = 9000;   // fixed port; website cannot change it
IPAddress tcpServerIp;
bool tcpServerIpOk = false;

#define BUTTON_PIN 27
#define RED_LED    17   // long press indicator
#define GREEN_LED  16   // short press indicator
#define BLUE_LED    2   // selection indicator: ON only when a web user selects this ESP32 IP
#define BUZZER_PIN 25   // active buzzer, change this pin if your wiring is different

const unsigned long DOT_TIME = 300;
const unsigned long DEBOUNCE_TIME = 35;  // lower debounce for faster button/LED response
const unsigned long RECONNECT_INTERVAL = 2000;

WiFiClient client;

bool lastReading = HIGH;
bool stableState = HIGH;
bool lastStableState = HIGH;
unsigned long lastDebounceTime = 0;
unsigned long pressStart = 0;
unsigned long lastReconnectTry = 0;

bool redState = false;
bool greenState = false;
bool blueState = false;
bool selectedByWeb = false;
String lastHoldState = "";
String incomingLine = "";
bool buzzerOn = false;
unsigned long buzzerOffAt = 0;
const unsigned long BUZZ_MS = 180;
const bool DEBUG_EVENT_LOG = false;  // set true if you want to print every BUTTON/LED/INPUT event

bool parseTcpServerIp() {
  tcpServerIpOk = tcpServerIp.fromString(TCP_SERVER_IP_TEXT);
  if (!tcpServerIpOk) {
    Serial.print("Invalid TCP_SERVER_IP_TEXT: ");
    Serial.println(TCP_SERVER_IP_TEXT);
  }
  return tcpServerIpOk;
}

bool isServerConnected() {
  return client.connected();
}

void sendLine(String line) {
  if (client.connected()) {
    client.println(line);
  }
  if (DEBUG_EVENT_LOG) {
    Serial.println(line);
  }
}

void sendLedState() {
  sendLine("LED|" + String(greenState ? 1 : 0) + "|" + String(redState ? 1 : 0) + "|" + String(blueState ? 1 : 0));
}

void setLedState(bool greenOn, bool redOn, bool blueOn, bool notify = true) {
  bool changed = (greenState != greenOn) || (redState != redOn) || (blueState != blueOn);
  greenState = greenOn;
  redState = redOn;
  blueState = blueOn;
  digitalWrite(GREEN_LED, greenState ? HIGH : LOW);
  digitalWrite(RED_LED, redState ? HIGH : LOW);
  digitalWrite(BLUE_LED, blueState ? HIGH : LOW);
  if (notify && changed) {
    sendLedState();
  }
}

void startBuzzerPulse() {
  digitalWrite(BUZZER_PIN, HIGH);
  buzzerOn = true;
  buzzerOffAt = millis() + BUZZ_MS;
}

void updateBuzzer() {
  if (buzzerOn && millis() >= buzzerOffAt) {
    digitalWrite(BUZZER_PIN, LOW);
    buzzerOn = false;
  }
}

void handleServerCommand(String cmd) {
  cmd.trim();
  if (cmd == "BUZZ") {
    startBuzzerPulse();
  } else if (cmd == "SELECTED") {
    selectedByWeb = true;
    setLedState(false, false, true);
  } else if (cmd == "UNSELECTED" || cmd == "DESELECTED") {
    selectedByWeb = false;
    setLedState(false, false, false);
  }
}

void readServerCommands() {
  if (!client.connected()) return;
  while (client.available()) {
    char c = client.read();
    if (c == '\n') {
      handleServerCommand(incomingLine);
      incomingLine = "";
    } else if (c != '\r') {
      incomingLine += c;
      if (incomingLine.length() > 80) incomingLine = "";
    }
  }
}

void connectToTcpServer() {
  if (WiFi.status() != WL_CONNECTED) return;
  if (client.connected()) return;

  unsigned long now = millis();
  if (now - lastReconnectTry < RECONNECT_INTERVAL) return;
  lastReconnectTry = now;

  if (!tcpServerIpOk && !parseTcpServerIp()) {
    Serial.println("TCP server IP is invalid. Fix TCP_SERVER_IP_TEXT in the code.");
    return;
  }

  Serial.print("Connecting to TCP server ");
  Serial.print(tcpServerIp);
  Serial.print(":");
  Serial.println(TCP_SERVER_PORT);

  client.stop();
  if (client.connect(tcpServerIp, TCP_SERVER_PORT)) {
    client.setNoDelay(true);
    selectedByWeb = false;
    setLedState(false, false, false, false); // TCP connected, but not selected by a web user yet: blue OFF
    sendLine("READY|ESP32_INPUT_ONLY");
    sendLine("IP|" + WiFi.localIP().toString());
    sendLine("CONNECTED|1");
    sendLedState();
    Serial.println("TCP server connected");
  } else {
    setLedState(false, false, false, false); // disconnected: all OFF
    Serial.println("TCP server connect failed");
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(BUTTON_PIN, INPUT_PULLUP);
  pinMode(RED_LED, OUTPUT);
  pinMode(GREEN_LED, OUTPUT);
  pinMode(BLUE_LED, OUTPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  digitalWrite(BUZZER_PIN, LOW);
  setLedState(false, false, false, false);

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  WiFi.setSleep(false);  // important: reduce Wi-Fi latency for real-time LED/button sync
  Serial.println("WiFi sleep disabled for faster TCP events");
  Serial.print("ESP32 IP: ");
  Serial.println(WiFi.localIP());

  parseTcpServerIp();
  Serial.print("Computer TCP server IP: ");
  if (tcpServerIpOk) {
    Serial.println(tcpServerIp);
  } else {
    Serial.println("INVALID");
  }
  Serial.print("Fixed TCP port: ");
  Serial.println(TCP_SERVER_PORT);
}

void loop() {
  updateBuzzer();

  if (!client.connected()) {
    // Not connected to computer TCP server: all LEDs OFF, including blue.
    selectedByWeb = false;
    setLedState(false, false, false, false);
    connectToTcpServer();
    delay(10);
    lastReading = digitalRead(BUTTON_PIN);
    stableState = lastReading;
    lastStableState = lastReading;
    return;
  }

  readServerCommands();

  bool reading = digitalRead(BUTTON_PIN);
  if (reading != lastReading) {
    lastDebounceTime = millis();
  }
  if ((millis() - lastDebounceTime) > DEBOUNCE_TIME) {
    stableState = reading;
  }

  // Button pressed: same LED behavior as the old project.
  // At the beginning of a press, green turns on.
  if (lastStableState == HIGH && stableState == LOW) {
    pressStart = millis();
    lastHoldState = "DOT";
    setLedState(true, false, selectedByWeb);
    sendLine("BUTTON|DOWN");
    sendLine("BUTTON|DOT");
  }

  // While holding: green before DOT_TIME, red after DOT_TIME.
  if (stableState == LOW) {
    unsigned long pressTime = millis() - pressStart;
    if (pressTime < DOT_TIME) {
      if (lastHoldState != "DOT") {
        lastHoldState = "DOT";
        setLedState(true, false, selectedByWeb);
        sendLine("BUTTON|DOT");
      }
    } else {
      if (lastHoldState != "DASH") {
        lastHoldState = "DASH";
        setLedState(false, true, selectedByWeb);
        sendLine("BUTTON|DASH");
      }
    }
  }

  // Button released: red/green turn off, blue stays ON only if web selected this ESP32.
  if (lastStableState == LOW && stableState == HIGH) {
    unsigned long pressTime = millis() - pressStart;
    setLedState(false, false, selectedByWeb);
    sendLine("BUTTON|UP");

    if (pressTime < DOT_TIME) {
      sendLine("INPUT|.");
    } else {
      sendLine("INPUT|-");
    }
    lastHoldState = "";
  }

  lastStableState = stableState;
  lastReading = reading;
}
