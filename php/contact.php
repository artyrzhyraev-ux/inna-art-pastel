<?php
// Contact form handler for Inna Art Pastel (Namecheap shared hosting, PHP 8+).
// Sends the message to the brand mailbox and an auto-reply to the visitor.
declare(strict_types=1);

$cfg = require __DIR__ . '/contact-config.php';

function back(string $to): void { header('Location: ' . $to, true, 303); exit; }
function clean(string $v, int $max): string {
    $v = trim(str_replace(["\r", "\0"], '', $v));
    return mb_substr($v, 0, $max);
}
function oneline(string $v): string { return preg_replace('/[\r\n\t]+/', ' ', $v); }

if ($_SERVER['REQUEST_METHOD'] !== 'POST') back($cfg['base'] . '/contact/');

$name    = oneline(clean($_POST['name'] ?? '', 100));
$email   = oneline(clean($_POST['email'] ?? '', 150));
$painting= oneline(clean($_POST['painting'] ?? '', 150));
$country = oneline(clean($_POST['country'] ?? '', 80));
$message = clean($_POST['message'] ?? '', 5000);
$hp      = $_POST['website'] ?? '';
$ts      = (int)($_POST['ts'] ?? 0);

$err = $cfg['base'] . '/contact/?error=1' . ($painting !== '' ? '' : '');

// Spam checks: honeypot, too-fast submit, link flood. Bots get a fake "thank you".
if ($hp !== '') back($cfg['base'] . '/thank-you/');
if ($ts > 0 && (microtime(true) * 1000 - $ts) < 3000) back($cfg['base'] . '/thank-you/');
if (preg_match_all('~https?://~i', $message) > 3) back($cfg['base'] . '/thank-you/');

if ($name === '' || $message === '' || !filter_var($email, FILTER_VALIDATE_EMAIL)) back($err);

// Rate limit: 5 messages per IP per hour.
$ip = $_SERVER['REMOTE_ADDR'] ?? 'x';
$dir = sys_get_temp_dir() . '/iap_rl';
@mkdir($dir, 0700, true);
$f = $dir . '/' . hash('sha256', $ip);
$hits = array_filter(array_map('intval', @file($f, FILE_IGNORE_NEW_LINES) ?: []), fn($t) => $t > time() - 3600);
if (count($hits) >= 5) back($err);
$hits[] = time();
@file_put_contents($f, implode("\n", $hits));

$from = $cfg['from'];
$site = $cfg['site_name'];
$subject = 'Website enquiry' . ($painting !== '' ? ': ' . $painting : '') . ' — ' . $name;
$body  = "New message from the {$site} website\n\n";
$body .= "Name:     {$name}\nEmail:    {$email}\nCountry:  " . ($country ?: '-') . "\nPainting: " . ($painting ?: '-') . "\n\n";
$body .= "Message:\n{$message}\n\n--\nReply to this email to answer {$name} directly.\n";

$enc = fn(string $s) => '=?UTF-8?B?' . base64_encode($s) . '?=';
$headers = [
    'From: ' . $enc($site) . " <{$from}>",
    'Reply-To: ' . $enc($name) . " <{$email}>",
    'MIME-Version: 1.0',
    'Content-Type: text/plain; charset=UTF-8',
    'Content-Transfer-Encoding: 8bit',
];
$ok = mail($cfg['to'], $enc($subject), $body, implode("\r\n", $headers), '-f' . $from);
if (!$ok) back($err);

// Auto-reply to the visitor
$reply  = "Hello {$name},\n\nThank you for your message" . ($painting !== '' ? " about \"{$painting}\"" : '') . ".\n";
$reply .= "Inna will reply within {$cfg['reply_days']} days.\n\nWarm regards,\n{$site}\n{$cfg['site_url']}\n";
$rh = [
    'From: ' . $enc($site) . " <{$from}>",
    'Reply-To: ' . $cfg['to'],
    'MIME-Version: 1.0',
    'Content-Type: text/plain; charset=UTF-8',
    'Content-Transfer-Encoding: 8bit',
    'Auto-Submitted: auto-replied',
];
@mail($email, $enc('Thank you, Inna will reply within ' . $cfg['reply_days'] . ' days'), $reply, implode("\r\n", $rh), '-f' . $from);

back($cfg['base'] . '/thank-you/');
