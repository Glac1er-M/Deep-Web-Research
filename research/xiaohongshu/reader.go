// Local read-only adapter for xpzouying/xiaohongshu-mcp v2.8.0.
// The worker receives a single JSON request over stdin. No HTTP listener.
package main

import (
	"context"
	"encoding/json"
	"errors"
	"github.com/go-rod/rod"
	"github.com/go-rod/rod/lib/launcher"
	"github.com/go-rod/rod/lib/launcher/flags"
	"github.com/sirupsen/logrus"
	xe "github.com/xpzouying/xiaohongshu-mcp/errors"
	x "github.com/xpzouying/xiaohongshu-mcp/xiaohongshu"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"time"
)

type input struct{ Action, Keyword, ID, Token string }
type obj map[string]any

func fail(err error) obj {
	switch {
	case errors.Is(err, xe.ErrVerificationRequired):
		return obj{"error": "verification_required"}
	case errors.Is(err, xe.ErrLoginRequired):
		return obj{"error": "login_required"}
	default:
		return obj{"error": "page_unavailable"}
	}
}

func run(q input) (out any) {
	stage := "chrome_start"
	defer func() {
		if recover() != nil {
			out = obj{"error": stage}
		}
	}()
	chrome := filepath.Join(os.Getenv("ProgramFiles"), "Google", "Chrome", "Application", "chrome.exe")
	profile := filepath.Join(os.Getenv("LOCALAPPDATA"), "JobFinderXHS", "chrome-profile")
	l := launcher.New().Bin(chrome).UserDataDir(profile).Headless(q.Action != "login")
	for _, f := range []string{"disable-site-isolation-trials", "disable-features", "disable-client-side-phishing-detection", "use-mock-keychain", "no-sandbox", "disable-popup-blocking"} {
		l.Delete(flags.Flag(f))
	}
	addr, err := l.Launch()
	if err != nil {
		return obj{"error": "chrome_start"}
	}
	browser := rod.New().ControlURL(addr).MustConnect()
	defer func() { _ = browser.Close(); time.Sleep(600 * time.Millisecond) }()
	page := browser.MustPage("about:blank")
	ctx, cancel := context.WithTimeout(context.Background(), 90*time.Second)
	defer cancel()
	stage = "login_check_failed"
	switch q.Action {
	case "login", "status":
		ok, err := x.NewLogin(page).CheckLoginStatus(ctx)
		if err != nil {
			return fail(err)
		}
		if q.Action == "login" && !ok {
			stage = "login_window_closed"
			wait, stop := context.WithTimeout(context.Background(), 5*time.Minute)
			defer stop()
			ok = x.NewLogin(page).WaitForLogin(wait)
			if ok {
				time.Sleep(2 * time.Second)
			}
		}
		if blocked := x.CheckPageBlocked(page); blocked != nil {
			return fail(blocked)
		}
		qr, _, _ := page.Has(".login-container .qrcode-img")
		app, _, _ := page.Has(".main-container")
		loginButton, _, _ := page.Has(".login-btn, .login-container, .login-modal")
		if !ok && !app && !qr && !loginButton {
			return obj{"error": "page_unavailable"}
		}
		return obj{"logged_in": ok, "qr_visible": qr}
	case "search":
		stage = "search_failed"
		if q.Keyword == "" || len(q.Keyword) > 300 {
			return obj{"error": "invalid_keyword"}
		}
		feeds, err := x.NewSearchAction(page).Search(ctx, q.Keyword)
		if err != nil {
			return fail(err)
		}
		if blocked := x.CheckPageBlocked(page); blocked != nil {
			return fail(blocked)
		}
		if exists, _, _ := page.Has(".login-container .qrcode-img"); exists {
			return obj{"error": "login_required"}
		}
		return obj{"feeds": feeds}
	case "detail":
		stage = "detail_failed"
		if !regexp.MustCompile("^[0-9a-f]{24}$").MatchString(q.ID) || q.Token == "" {
			return obj{"error": "invalid_note"}
		}
		data, err := x.NewFeedDetailAction(page).GetFeedDetail(ctx, q.ID, q.Token, false, x.DefaultCommentLoadConfig())
		if err != nil {
			return fail(err)
		}
		if blocked := x.CheckPageBlocked(page); blocked != nil {
			return fail(blocked)
		}
		return data
	}
	return obj{"error": "unknown_action"}
}
func main() {
	logrus.SetOutput(io.Discard)
	var q input
	if json.NewDecoder(os.Stdin).Decode(&q) != nil {
		os.Exit(2)
	}
	json.NewEncoder(os.Stdout).Encode(run(q))
}
