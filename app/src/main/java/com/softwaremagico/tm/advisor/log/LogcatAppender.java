/*
 *  Copyright (C) 2026 Softwaremagico
 *
 *  This software is designed by Jorge Hortelano Otero. Jorge Hortelano Otero  <softwaremagico@gmail.com> Valencia (Spain).
 *
 *  This program is free software; you can redistribute it and/or modify it under  the terms of the GNU General Public License as published by the Free Software Foundation; either version 2 of the License, or (at your option) any later version.
 *
 *  This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.
 *
 *  You should have received a copy of the GNU General Public License along with this Program; If not, see <http://www.gnu.org/licenses/gpl-3.0.html>.
 */

package com.softwaremagico.tm.advisor.log;

import android.util.Log;

import org.apache.logging.log4j.Level;
import org.apache.logging.log4j.core.Appender;
import org.apache.logging.log4j.core.Core;
import org.apache.logging.log4j.core.Filter;
import org.apache.logging.log4j.core.Layout;
import org.apache.logging.log4j.core.LogEvent;
import org.apache.logging.log4j.core.appender.AbstractAppender;
import org.apache.logging.log4j.core.config.Property;
import org.apache.logging.log4j.core.config.plugins.Plugin;
import org.apache.logging.log4j.core.config.plugins.PluginAttribute;
import org.apache.logging.log4j.core.config.plugins.PluginElement;
import org.apache.logging.log4j.core.config.plugins.PluginFactory;
import org.apache.logging.log4j.core.layout.PatternLayout;

import java.io.Serializable;
import java.nio.charset.StandardCharsets;

/**
 * Log4j 2 appender that writes log events to Android's Logcat using android.util.Log.
 * Outside the Android runtime (e.g. local unit tests) events are written to standard output.
 */
@Plugin(name = "Logcat", category = Core.CATEGORY_NAME, elementType = Appender.ELEMENT_TYPE)
public class LogcatAppender extends AbstractAppender {

    private static final boolean IS_ANDROID_RUNTIME = isAndroidRuntime();

    private final String tag;

    protected LogcatAppender(final String name, final String tag, final Filter filter,
                             final Layout<? extends Serializable> layout, final boolean ignoreExceptions) {
        super(name, filter, layout, ignoreExceptions, Property.EMPTY_ARRAY);
        this.tag = tag;
    }

    /**
     * Creates a Logcat appender instance.
     *
     * @param name             name of the appender.
     * @param tag              optional Logcat tag override.
     * @param layout           layout used to format events.
     * @param filter           optional filter.
     * @param ignoreExceptions whether exceptions during logging must be suppressed.
     * @return a new LogcatAppender instance, or null if name is missing.
     */
    @PluginFactory
    public static LogcatAppender createAppender(
            @PluginAttribute("name") final String name,
            @PluginAttribute("tag") final String tag,
            @PluginElement("Layout") final Layout<? extends Serializable> layout,
            @PluginElement("Filter") final Filter filter,
            @PluginAttribute(value = "ignoreExceptions", defaultBoolean = true) final boolean ignoreExceptions) {
        if (name == null) {
            LOGGER.error("No name provided for LogcatAppender");
            return null;
        }
        final Layout<? extends Serializable> eventLayout = layout != null
                ? layout : PatternLayout.newBuilder().withPattern("%m%n").build();
        return new LogcatAppender(name, tag, filter, eventLayout, ignoreExceptions);
    }

    @Override
    public void append(final LogEvent event) {
        if (event == null) {
            return;
        }
        final String message = formatMessage(event);
        final String logTag = tag != null && !tag.isEmpty() ? tag : buildTag(event.getLoggerName());
        final int priority = toLogPriority(event.getLevel());
        try {
            if (IS_ANDROID_RUNTIME) {
                if (Log.isLoggable(logTag, priority)) {
                    Log.println(priority, logTag, message);
                }
            } else {
                System.out.println(priority + "/" + logTag + ": " + message);
            }
        } catch (final RuntimeException e) {
            if (!ignoreExceptions()) {
                throw e;
            }
            LOGGER.warn("Unable to write to Logcat: {}", e.getMessage());
        }
    }

    private String formatMessage(final LogEvent event) {
        final String message;
        if (getLayout() != null) {
            message = new String(getLayout().toByteArray(event), StandardCharsets.UTF_8);
        } else {
            message = event.getMessage().getFormattedMessage();
        }
        if (message.endsWith("\r\n")) {
            return message.substring(0, message.length() - 2);
        }
        if (message.endsWith("\n")) {
            return message.substring(0, message.length() - 1);
        }
        return message;
    }

    private static String buildTag(final String loggerName) {
        if (loggerName == null || loggerName.isEmpty()) {
            return "Advisor";
        }
        return loggerName;
    }

    private static boolean isAndroidRuntime() {
        final String vmName = System.getProperty("java.vm.name");
        return vmName != null && (vmName.contains("Dalvik") || vmName.contains("ART"));
    }

    static int toLogPriority(final Level level) {
        if (level == Level.FATAL) {
            return Log.ASSERT;
        }
        if (level == Level.ERROR) {
            return Log.ERROR;
        }
        if (level == Level.WARN) {
            return Log.WARN;
        }
        if (level == Level.DEBUG) {
            return Log.DEBUG;
        }
        if (level == Level.TRACE) {
            return Log.VERBOSE;
        }
        return Log.INFO;
    }
}
